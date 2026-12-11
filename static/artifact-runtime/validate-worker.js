/* Trusted syntax validator. Generated source is parsed as data; it is never executed. */
importScripts('/artifact-runtime/typescript.js');
self.onmessage = (event) => {
  const files = event.data?.files;
  const issues = [];
  if (!files || typeof files !== 'object') return self.postMessage({issues, error:'Invalid project'});
  try {
    let size = 0;
    for (const [name, source] of Object.entries(files)) {
      if (typeof source !== 'string' || !/\.(?:tsx|jsx|ts|js|mjs|cjs)$/.test(name)) continue;
      size += source.length;
      if (size > 1000000 || Object.keys(files).length > 100) throw Error('Project exceeds validation limits');
      const result = ts.transpileModule(source, {fileName:name, reportDiagnostics:true, compilerOptions:{jsx:ts.JsxEmit.React, module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020,esModuleInterop:true}});
      for (const diagnostic of result.diagnostics || []) {
        if (diagnostic.category !== ts.DiagnosticCategory.Error) continue;
        const location = diagnostic.file && typeof diagnostic.start==='number' ? diagnostic.file.getLineAndCharacterOfPosition(diagnostic.start) : null;
        issues.push({file:name,line:location?location.line+1:null,message:ts.flattenDiagnosticMessageText(diagnostic.messageText,' ')});
        if (issues.length>=50) break;
      }
      if (issues.length>=50) break;
    }
    self.postMessage({issues});
  } catch(error) { self.postMessage({issues,error:String(error.message||error)}); }
};
