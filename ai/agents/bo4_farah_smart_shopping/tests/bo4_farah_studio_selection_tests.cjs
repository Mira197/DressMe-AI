// Studio event regression checks. All uploads and recognition are mocked.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../../../..');
const ts=require(path.join(root,'frontend/node_modules/typescript'));
const source=fs.readFileSync(path.join(root,'frontend/src/components/bo4_farah_TypeAwareStudio.tsx'),'utf8');
const code=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,target:ts.ScriptTarget.ES2020}}).outputText;
const state=[];let cursor=0,uploads=0;
const react={useState(initial){const i=cursor++;if(!(i in state))state[i]=initial;return[state[i],v=>state[i]=typeof v==='function'?v(state[i]):v]},useRef(initial){const i=cursor++;return state[i]||(state[i]={current:initial})},useMemo(fn){return fn()}};
const jsx=(type,props)=>({type,props});const out={};
vm.runInNewContext(code,{exports:out,URL:{createObjectURL:()=> 'blob:mock'},require(name){
 if(name==='react')return react;
 if(name==='react/jsx-runtime')return {jsx,jsxs:jsx};
 if(name.endsWith('product_state'))return {articleName:()=> 'blazer noir'};
 return {validateFile(){},uploadImage:async()=>({image_id:`new-${++uploads}`}),identifyImage:async()=>({category:'outerwear'})};
}});
const owned=Array.from({length:20},(_,i)=>({upload:{image_id:`owned-${i}`},preview:'test',category:'tops'}));
function render(){cursor=0;return out.default({owned})}
function nodes(node,predicate){if(!node||typeof node!=='object')return [];if(Array.isArray(node))return node.flatMap(n=>nodes(n,predicate));return [...(predicate(node)?[node]:[]),...nodes(node.props?.children,predicate)]}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 let tree=render();
 const input=nodes(tree,n=>n.type==='input'&&n.props.type==='file')[0];
 input.props.onChange({target:{files:[{}],value:'test'}});await tick();
 tree=render();assert.equal(uploads,1,'20 owned items must not prevent importing one context piece');
 assert.ok(nodes(tree,n=>n.type==='strong').some(n=>n.props.children==='Blazer noir'));
 const candidateGrid=nodes(tree,n=>n.props?.className==='bo4-studio-grid')[1];
 candidateGrid.props.onDrop({preventDefault(){},dataTransfer:{getData:()=>'',files:[{}]}});await tick();
 render();assert.equal(uploads,2,'Windows file drop must use the existing upload mechanism');
 console.log('Studio regressions passed: wardrobe over 12, context import, Windows file drop, formatted names.');
})().catch(e=>{console.error(e);process.exitCode=1});
