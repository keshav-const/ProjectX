// Parse source text only. No imports from the supplied repository, transpilation or execution.
import ts from "typescript";
import { readFileSync } from "node:fs";
const files = JSON.parse(readFileSync(0, "utf8"));
const result = [];
for (const file of files) {
  const tree = ts.createSourceFile(file.path, file.source, ts.ScriptTarget.Latest, true,
    file.path.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
  const symbols = [], imports = [], calls = [];
  let truncated = false;
  const add = (array, value, limit) => {
    if (array.length < limit) array.push(value); else truncated = true;
  };
  const visit = (node, scope = "") => {
    let next = scope;
    if (ts.isFunctionDeclaration(node) || ts.isClassDeclaration(node) || ts.isMethodDeclaration(node) ||
        ts.isInterfaceDeclaration(node) || ts.isTypeAliasDeclaration(node) ||
        (ts.isVariableDeclaration(node) && node.initializer && (ts.isArrowFunction(node.initializer) || ts.isFunctionExpression(node.initializer)))) {
      if (node.name && ts.isIdentifier(node.name)) {
        const name = node.name.text.slice(0, 120);
        next = scope ? scope + "." + name : name;
        const kind = ts.isClassDeclaration(node) ? "class" : ts.isInterfaceDeclaration(node) ? "interface" :
          ts.isTypeAliasDeclaration(node) ? "type" : "function";
        add(symbols,{name:next.slice(0,240),kind,line:tree.getLineAndCharacterOfPosition(node.getStart(tree)).line+1,
          end_line:tree.getLineAndCharacterOfPosition(node.end).line+1},150);
      }
    }
    if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier)) {
      add(imports,node.moduleSpecifier.text.slice(0,240),100);
    }
    if (ts.isCallExpression(node) && (ts.isIdentifier(node.expression) || ts.isPropertyAccessExpression(node.expression))) {
      add(calls,{caller:scope.slice(0,240),callee:node.expression.getText(tree).slice(0,240),
        line:tree.getLineAndCharacterOfPosition(node.getStart(tree)).line+1},150);
    }
    ts.forEachChild(node, child => visit(child,next));
  };
  try { visit(tree); result.push({path:file.path,symbols,imports,calls,parse_errors:tree.parseDiagnostics.length,truncated}); }
  catch { result.push({path:file.path,symbols:[],imports:[],calls:[],parse_errors:1,truncated:true}); }
}
process.stdout.write(JSON.stringify(result));
