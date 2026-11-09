/** Loopback-only experimental viewer. Exposes ONLY the specified BO1 lab output. */
import {createServer} from "vite"
import path from "node:path"
import fs from "node:fs"
import {fileURLToPath} from "node:url"
const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..")
const allowed = path.resolve(frontend, "../ai/bo1_aya/.cache/bo1_aya_3d_quality")
const root = path.resolve(process.argv[2] || "")
if (!root.startsWith(allowed + path.sep) || !fs.existsSync(path.join(root,"bo1_aya_results.json"))) throw Error("Supply an existing isolated BO1 quality run directory")
const types={".glb":"model/gltf-binary",".png":"image/png",".json":"application/json"}
const server=await createServer({root:frontend,server:{host:"127.0.0.1",port:8845,strictPort:true},plugins:[{name:"bo1-quality-files",configureServer(s){s.middlewares.use("/bo1-quality-assets",(req,res)=>{
  let name; try{name=decodeURIComponent(new URL(req.url,"http://localhost").pathname.slice(1))}catch{res.statusCode=400;res.end();return}
  if(!/^bo1_aya_[\w.-]+\.(glb|png|json)$/.test(name)){res.statusCode=404;res.end();return}
  const target=path.join(root,name)
  if(!fs.existsSync(target)||!fs.statSync(target).isFile()||fs.lstatSync(target).isSymbolicLink()){res.statusCode=404;res.end();return}
  res.setHeader("Content-Type",types[path.extname(name)]);res.setHeader("Cache-Control","no-store");fs.createReadStream(target).pipe(res)
})}}]})
await server.listen()
console.log("BO1 comparison: http://127.0.0.1:8845/src/components/bo1_aya/bo1_aya_3DQualityLab.html")
for(const signal of ["SIGINT","SIGTERM"])process.on(signal,async()=>{await server.close();process.exit(0)})
