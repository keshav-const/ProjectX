"""Selective syntax-based repository intelligence, not a full semantic graph."""
import ast
from dataclasses import asdict
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import tempfile
from investigator.process import run_bounded
from .github_source import SourceSnapshot

HERE=Path(__file__).resolve().parent

def python_index(path,source):
    symbols=[];imports=[];calls=[];truncated=False
    def add(target,item,limit):
        nonlocal truncated
        if len(target)<limit:target.append(item)
        else:truncated=True
    class Visitor(ast.NodeVisitor):
        scope=[]
        def visit_FunctionDef(self,node):
            self.definition(node,"function")
        visit_AsyncFunctionDef=visit_FunctionDef
        def visit_ClassDef(self,node):self.definition(node,"class")
        def definition(self,node,kind):
            self.scope.append(node.name)
            add(symbols,{"name":".".join(self.scope)[:240],"kind":kind,"line":node.lineno,"end_line":node.end_lineno},150)
            self.generic_visit(node)
            self.scope.pop()
        def visit_Import(self,node):
            for alias in node.names:add(imports,alias.name[:240],100)
        def visit_ImportFrom(self,node):
            add(imports,("."*node.level+(node.module or ""))[:240],100)
        def visit_Call(self,node):
            if isinstance(node.func,ast.Name):callee=node.func.id
            elif isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name):callee=node.func.value.id+"."+node.func.attr
            else:callee=""
            if callee:add(calls,{"caller":".".join(self.scope)[:240],"callee":callee[:240],"line":node.lineno},150)
            self.generic_visit(node)
    try:
        Visitor().visit(ast.parse(source,filename=path))
        errors=0
    except (SyntaxError,RecursionError,ValueError):
        symbols=[];imports=[];calls=[];errors=1;truncated=True
    return {"path":path,"symbols":symbols,"imports":imports,"calls":calls,"parse_errors":errors,"truncated":truncated}

def typescript_index(files):
    if not files:return []
    node=shutil.which("node")
    if not node:raise ValueError("Node and the installed TypeScript parser are required")
    data=json.dumps([{"path":f.path,"source":f.source} for f in files]).encode()
    with tempfile.TemporaryFile() as stream:
        stream.write(data);stream.seek(0)
        outcome=run_bounded([node,str(HERE/"parse_typescript.mjs")],
                            cwd=HERE,env={"PATH":os.defpath,"LANG":"C.UTF-8"},timeout=20,
                            output_limit=2*1024*1024,tail_limit=2*1024*1024,stdin=stream)
    if outcome.reason!="completed" or outcome.returncode!=0:raise ValueError("TypeScript static parser failed or exceeded budget")
    result=json.loads(outcome.stdout)
    if not isinstance(result,list) or [x["path"] for x in result]!=[f.path for f in files]: raise ValueError("Parser identity mismatch")
    return result

def relative_edges(path,imports,paths):
    edges=[]
    for spec in imports:
        candidates=[]
        if path.endswith(".py"):
            if spec.startswith("."):
                level=len(spec)-len(spec.lstrip("."))
                base=PurePosixPath(path).parent
                for _ in range(level-1):base=base.parent
                target=str(base / spec.lstrip(".").replace(".","/"))
            else:target=spec.replace(".","/")
            candidates=[target+".py",target+"/__init__.py"]
        elif spec.startswith(("./","../")):
            target=posixpath.normpath(posixpath.join(posixpath.dirname(path),spec))
            stem=re.sub(r"\.(?:js|mjs|cjs)$","",target)
            candidates=[target,*[stem+x for x in (".ts",".mts",".cts",".tsx")],*[target+"/index"+x for x in (".ts",".tsx")]]
        for target in candidates:
            if target in paths:
                edges.append({"import":spec,"target":target});break
    return edges

def build_index(snapshot:SourceSnapshot):
    records={f.path:python_index(f.path,f.source) for f in snapshot.files if f.path.endswith(".py")}
    records.update({r["path"]:r for r in typescript_index([f for f in snapshot.files if not f.path.endswith(".py")])})
    files=[]
    for f in snapshot.files:
        record=records[f.path]
        files.append({**asdict(f),**record,"edges":relative_edges(f.path,record["imports"],records),
                      "is_test":bool(re.search(r"(^|/)(tests?|__tests__)/|(^|/)test_|\.(test|spec)\.",f.path))})
    return {"schema_version":"index-1","repository":snapshot.repository,"commit":snapshot.commit,"tree":snapshot.tree,
            "files":files,"skipped_supported_files":snapshot.skipped,
            "limitations":["Selective syntax-only index; calls are syntactic, not type-resolved.","Unresolved imports, dynamic calls and skipped files may hide relevant context."]}

def search_index(index,query,limit=8):
    terms=set(re.findall(r"[A-Za-z0-9_]+",query.lower()))
    if not terms:return []
    results=[]
    for file in index["files"]:
        lines=file["source"].splitlines()
        for symbol in file["symbols"]:
            name=symbol["name"].lower()
            score=sum(5 for term in terms if term in name)+sum(1 for term in terms if term in file["path"].lower())
            score+=sum(1 for term in terms if any(term in c["callee"].lower() for c in file["calls"] if c["caller"]==symbol["name"]))
            if not score:continue
            start=max(1,symbol["line"]-2);end=min(symbol["end_line"]+2,start+29,len(lines))
            snippet="\n".join(lines[start-1:end])[:2500]
            end=start+max(0,len(snippet.splitlines())-1)
            results.append({"path":file["path"],"git_sha":file["git_sha"],"symbol":symbol["name"],"kind":symbol["kind"],
                            "line":start,"end_line":end,"source":snippet,"is_test":file["is_test"],"score":score,
                            "imports":file["edges"][:12],"calls":[c for c in file["calls"] if c["caller"]==symbol["name"]][:12]})
    return sorted(results,key=lambda r:(-r["score"],r["path"],r["line"]))[:limit]
