"""Opt-in acceptance tests against a TEAM-SUPPLIED real ASGI application.

No accounts, credentials, wardrobe records, HTTP routes or fixtures are invented.
Disabled by default. Factory must supply two real existing sessions and an
authoritative list of public image IDs owned by account A. Never commit them.
These tests do not validate browser cookie policy or claim fashion accuracy.
"""
from dataclasses import dataclass,field
import importlib
import importlib.util
import os
from pathlib import Path
import re
import pytest
from fastapi.testclient import TestClient
from ai.agents.bo4_farah_smart_shopping.bo4_farah_api_schemas import AnalyzeInput
from ai.agents.bo4_farah_smart_shopping.data.bo4_farah_polyvore_parquet_inspector import _local


@dataclass(repr=False)
class RealCase:
    app: object
    request_a: dict=field(repr=False)
    headers_a: dict=field(repr=False)
    headers_b: dict=field(repr=False)
    owned_image_ids_a: set=field(repr=False)
    private_image_b: str=field(repr=False)

    def __repr__(self):return 'RealCase(credentials_and_private_references_redacted)'


@pytest.fixture(scope='module')
def real_case():
    if os.environ.get('BO4_FARAH_RUN_REAL_APP_CONTRACT')!='1':
        pytest.skip('Real authentication/ownership infrastructure not supplied; opt-in required')
    specification=os.environ.get('BO4_FARAH_REAL_APP_FACTORY','')
    module,separator,name=specification.partition(':')
    if (not separator or not module.startswith('ai.agents.bo4_farah_smart_shopping.')
            or not module.rsplit('.',1)[-1].startswith('bo4_farah_') or not name.isidentifier()):
        pytest.fail('Supply an approved BO4 module:function factory; no credentials in this variable',pytrace=False)
    spec=importlib.util.find_spec(module)
    if spec is None or spec.origin is None:pytest.fail('Real-app factory module missing',pytrace=False)
    _local(Path(spec.origin))
    try:
        # Invocation is deliberately AFTER explicit opt-in. Team factory must
        # not create users or mutate source wardrobe data to satisfy assertions.
        data=getattr(importlib.import_module(module),name)()
        case=RealCase(**data)
        body=AnalyzeInput.model_validate(case.request_a)
        if body.provider!='local' or body.cloud_consent:
            raise ValueError('Only local analysis permitted')
        if not case.headers_a or not case.headers_b or case.headers_a==case.headers_b:
            raise ValueError('Two distinct existing sessions required')
        identifiers={body.candidate.image_id,case.private_image_b,*case.owned_image_ids_a}
        if not all(isinstance(i,str) and re.fullmatch('[0-9a-f]{32}',i) for i in identifiers):
            raise ValueError('Actual opaque image references required')
        if case.private_image_b in case.owned_image_ids_a:
            raise ValueError('Cross-owner private image must not belong to A')
        if not case.owned_image_ids_a:raise ValueError('A real nonempty wardrobe is required')
    except Exception:
        pytest.fail('Real-app factory is incomplete/invalid; inspect it locally without printing secrets',pytrace=False)
    return case


def test_real_session_can_analyze_actual_wardrobe(real_case):
    with TestClient(real_case.app,base_url='http://127.0.0.1',follow_redirects=False) as client:
        response=client.post('/bo4/analyze',json=real_case.request_a,headers=real_case.headers_a)
        assert response.status_code==200,'Actual signed-in local analysis must succeed'
        value=response.json()
        assert value['decision']['recommendation'] in ('skip','insufficient_information')
        assert isinstance(value['budget']['status'],str)
        assert isinstance(value['tool_calls'],list) and value['tool_calls']
        assert value['candidate_source']['image_id']==real_case.request_a['candidate']['image_id']
        matches=value['redundancy'].get('matches',[])
        assert all(row['product_id'] in real_case.owned_image_ids_a for row in matches),'Foreign wardrobe evidence'
        allowed=set(real_case.owned_image_ids_a)|{real_case.request_a['candidate']['image_id']}
        ideas=value.get('purchase_assessment',{}).get('outfit_ideas',[])
        assert all(set(idea['image_ids'])<=allowed for idea in ideas),'Foreign outfit constituent'
        assert all(not idea.get('compatibility_validated',False) for idea in ideas)


def test_no_session_is_not_a_default_demo_owner(real_case):
    with TestClient(real_case.app,base_url='http://127.0.0.1',follow_redirects=False) as client:
        response=client.post('/bo4/analyze',json=real_case.request_a)
        assert response.status_code==401,'Anonymous request must not fall back to request-user'


def test_other_real_session_cannot_use_a_private_candidate(real_case):
    with TestClient(real_case.app,base_url='http://127.0.0.1',follow_redirects=False) as client:
        response=client.post('/bo4/analyze',json=real_case.request_a,headers=real_case.headers_b)
        assert response.status_code in (403,404),'Account B must not analyze A private image'


def test_foreign_image_in_context_is_refused(real_case):
    body={**real_case.request_a,'outfit_context':[{'image_id':real_case.private_image_b,'category':None}]}
    with TestClient(real_case.app,base_url='http://127.0.0.1',follow_redirects=False) as client:
        response=client.post('/bo4/analyze',json=body,headers=real_case.headers_a)
        assert response.status_code in (403,404),'Foreign context must fail before model execution'


def test_owner_override_is_rejected(real_case):
    # This is an invalid field test, not a fabricated user/account.
    body={**real_case.request_a,'owner_id':'forbidden-client-owner-field'}
    with TestClient(real_case.app,base_url='http://127.0.0.1',follow_redirects=False) as client:
        response=client.post('/bo4/analyze',json=body,headers=real_case.headers_a)
        assert response.status_code==422


def test_private_image_preview_requires_ownership(real_case):
    with TestClient(real_case.app,base_url='http://127.0.0.1',follow_redirects=False) as client:
        response=client.get('/bo4/images/'+real_case.private_image_b,headers=real_case.headers_a)
        assert response.status_code in (403,404),'Image previews need ACLs too'
