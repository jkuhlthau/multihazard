import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
const dir=path.dirname(fileURLToPath(import.meta.url));
const skill=path.join(process.env.USERPROFILE,'/.codex/plugins/cache/openai-primary-runtime/presentations/26.1123.11515/skills/presentations');
const helpers=path.join(skill,'container_tools');
const {finalizePresentation}=await import(pathToFileURL(path.join(helpers,'artifact_tool_utils.mjs')).href);
await finalizePresentation({
 workspaceDir:process.cwd(),
 candidatePath:path.join(dir,'draft.pptx'),
 finalPath:path.join(path.dirname(dir),'Story_County_Multihazard_Presentation.pptx'),
 pythonExecutable:path.resolve('.venv-agentic-geoai/Scripts/python.exe'),
 integrityValidatorPath:path.join(helpers,'inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(helpers,'inspect_presentation_layout_geometry.py'),
 explicitTotalSlideCount:8,
 requiredNativeTableOwnerSlides:[3,6],
 fontPolicy:{basis:'design',families:['Times New Roman']},
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit','--require-native-table-slide','3','--require-native-table-slide','6'],
 verifyArtifactToolImport:true,
 receiptPath:path.join(dir,'validation.json')
});
