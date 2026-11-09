/** Cross-language contract test: real BO1 HTTP handlers + temporary stores,
 * synthetic CLIP only. No running development server, no Groq or model download.
 */
import assert from "node:assert/strict"
import { existsSync, readFileSync } from "node:fs"
import { spawnSync } from "node:child_process"
import { fileURLToPath } from "node:url"
import { test } from "node:test"
import ts from "typescript"

const englishCopyUrl = 'data:text/javascript;base64,'+Buffer.from(ts.transpileModule(readFileSync(new URL("./bo1_aya_englishCopy.ts",import.meta.url),'utf8'),{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText).toString('base64')
const repo = fileURLToPath(new URL("../../../", import.meta.url))
const python = process.env.BO1_AYA_TEST_PYTHON || fileURLToPath(new URL("../../../ai/bo1_aya/bo1_aya_venv/Scripts/python.exe", import.meta.url))
const policySource = readFileSync(new URL("../components/bo1_aya/bo1_aya_fashionUniversePolicy.ts", import.meta.url), "utf8")
const compiled = ts.transpileModule(policySource, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText.replace(/(?:\.\.\/)*services\/bo1_aya_englishCopy|\.\/bo1_aya_englishCopy/g, englishCopyUrl)
const policy = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`)
// Invoke the SAME production mapping used by the hook, rather than handcrafting
// a clean body that would miss runtime fields leaked by a prediction spread.
const decisionMapper = `import { readFileSync } from "node:fs";
import { bo1AyaFashionDecisionPayload } from "data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}";
const input=JSON.parse(readFileSync(0,"utf8"));
console.log(JSON.stringify(bo1AyaFashionDecisionPayload(input.review,input.decision,input.choice,input.ack)));`
test("real API classification/proposal/decision/confirmed JSON is accepted by React, including sha256 version", {
  skip: !existsSync(python) ? "BO1 Windows venv not available; run this cross-language test with the BO1 interpreter" : false,
}, () => {
  const script = `
import json, os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from fastapi.testclient import TestClient
from PIL import Image
from ai.bo1_aya.bo1_aya_api import create_app
from ai.bo1_aya.bo1_aya_database import BO1_ROOT
from ai.bo1_aya.bo1_aya_fashion_universe import BO1FashionUniverse
from ai.bo1_aya.bo1_aya_test_fashion_universe import FakeRuntime, vector
from ai.bo1_aya.bo1_aya_test_api import ScriptedModel, OfflineAttributeAnalyzer, _add_indexed
os.environ["BO1_ENABLE_DEV_API"] = "1"
with TemporaryDirectory(prefix="bo1_aya_http_contract_", dir=BO1_ROOT) as tmp:
    app = create_app(llm=ScriptedModel([]), analyzer=OfflineAttributeAnalyzer(), root=Path(tmp))
    with TestClient(app) as client:
        runtime = FakeRuntime()
        runtime.encode_text = lambda prompts: tuple(vector(1) if i in (6,7) else vector(.6,.8) if i in (0,1) else vector(-1) for i in range(30))
        app.state.runner.business._fashion_classifier = BO1FashionUniverse(runtime)
        item = _add_indexed(client, app, category="jacket", color="black")
        for _ in range(3):
            _add_indexed(client, app, category="jacket", color="black")
        Image.new("RGB", (12, 12), "black").save(Path(tmp)/"bo1_aya_images"/f"bo1_aya_{item.garment_id}.png")
        root = f"/api/bo1-aya/garments/{item.garment_id}/fashion"
        cases = []
        for corner in ("Outerwear Lab", "Knit & Tops"):
            session = str(uuid4())
            classified = client.post(root+"/classify", json={"session_id":session})
            classified.raise_for_status()
            proposal = classified.json()
            retrieved = client.get(root+"/proposals/"+proposal["analysis_id"], params={"session_id":session})
            retrieved.raise_for_status()
            created = client.post(root+"/confirmations", json={"session_id":session,"analysis_id":proposal["analysis_id"]})
            created.raise_for_status()
            review = created.json()
            assert len(review["duplicate_snapshot"]["candidates"]) == 3
            raw_choice = review["classification"]["prediction"]
            url = root+"/confirmations/"+review["confirmation_id"]+"/decision"
            old_payload = {"confirmation_id":review["confirmation_id"],"garment_id":str(item.garment_id),
                "session_id":session,"decision":"approve",**raw_choice,"acknowledge_duplicates":True}
            old = client.post(url, json=old_payload)
            assert old.status_code == 422
            assert any(e["loc"] == ["body","score"] and e["type"] == "extra_forbidden" for e in old.json()["detail"])
            # Raw Top-1 contains score. Manual correction has no such extra field.
            choice = raw_choice if corner == raw_choice["corner"] else {"universe":"Wardrobe Studio","corner":corner}
            mapped = subprocess.run(["node","--input-type=module","-e",${JSON.stringify(decisionMapper)}],
                input=json.dumps({"review":review,"decision":"approve","choice":choice,"ack":True}),
                text=True,capture_output=True,check=True,timeout=15)
            payload = json.loads(mapped.stdout)
            assert "score" not in payload and "action" not in payload
            no_ack = {**payload,"acknowledge_duplicates":False}
            invalid_corner = {**payload,"corner":"invalid_corner"}
            invalid_action = {k:v for k,v in payload.items() if k != "decision"}
            invalid_action["action"] = "approve"
            denied = [client.post(url,json=bad).status_code for bad in (no_ack,invalid_corner,invalid_action)]
            assert denied == [422,422,422]
            assert client.get(root+"/confirmations/"+review["confirmation_id"],params={"session_id":session}).json()["status"] == "pending"
            decided = client.post(url, json=payload)
            decided.raise_for_status()
            confirmed = client.get(root+"/confirmed")
            confirmed.raise_for_status()
            detail = client.get(f"/api/bo1-aya/garments/{item.garment_id}").json()
            cases.append({"statuses":[classified.status_code,retrieved.status_code,created.status_code,decided.status_code,confirmed.status_code],
                "proposal":proposal,"retrieved":retrieved.json(),"pending":review,"decided":decided.json(),
                "confirmed":confirmed.json(),"category":detail["metadata"]["category"],"corner":corner,
                "payload":payload,"old_error":old.json(),"denied":denied})
        print(json.dumps(cases))
`
  const result = spawnSync(python, ["-B", "-c", script], { cwd: repo, encoding: "utf8", timeout: 60000,
    env: { ...process.env, HF_HUB_OFFLINE: "1", TRANSFORMERS_OFFLINE: "1", BO1_RUN_GROQ_INTEGRATION: "0" } })
  assert.equal(result.status, 0, result.stderr || result.error?.message)
  const cases = JSON.parse(result.stdout)
  for (const c of cases) {
    assert.deepEqual(c.statuses, [200, 200, 200, 200, 200])
    assert.equal(c.category, "jacket")
    assert.equal(c.pending.duplicate_snapshot.candidates.length, 3)
    assert.deepEqual(c.denied, [422, 422, 422])
    assert.equal(c.payload.score, undefined)
    assert.equal(c.payload.acknowledge_duplicates, true)
    assert.equal(c.payload.decision, "approve")
    assert.ok(c.old_error.detail.some(e => e.type === "extra_forbidden" && e.loc.join(".") === "body.score"))
    assert.deepEqual(c.proposal, c.retrieved)
    assert.match(c.proposal.classification.config_version, /^sha256:[0-9a-f]{64}$/)
    assert.ok(policy.bo1AyaFashionClassificationValid(c.proposal.classification))
    for (const record of [c.pending, c.decided, c.confirmed]) assert.ok(policy.bo1AyaFashionReviewValid(record))
    assert.equal(c.pending.status, "pending")
    assert.equal(c.confirmed.final_corner, c.corner)
    const items = [{ metadata: { garment_id: c.confirmed.garment_id } }]
    assert.equal(policy.bo1AyaFashionGroup(items, new Map([[c.pending.garment_id, c.pending]]), c.corner).length, 0)
    assert.equal(policy.bo1AyaFashionGroup(items, new Map([[c.confirmed.garment_id, c.confirmed]]), c.corner).length, 1)
  }
})
