import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { serverText } from '@/server-text'

export type Lang = 'vi' | 'en'

// khoá: [tiếng Việt, tiếng Anh]. {n} là chỗ điền giá trị.
const DICT = {
  title: ['Yêu cầu → code', 'Requirement → code'],
  run: ['Luồng chạy', 'Run'], cfg: ['Cấu hình', 'Settings'], repo: ['Repo', 'Repos'], sub: ['Subagent', 'Subagents'],
  orch: ['Orchestrator', 'Orchestrator'], mcp: ['MCP', 'MCP'], rag: ['RAG', 'RAG'], skill: ['Skill', 'Skills'],
  trace: ['Trace', 'Trace'], hist: ['Lịch sử', 'History'], arch: ['Kiến trúc', 'Architecture'],

  nRepo: ['Phân tích repo', 'Analyze repos'], nReq: ['Yêu cầu', 'Requirement'], nSpec: ['Spec', 'Spec'],
  nTc: ['Test case', 'Test cases'], nOk: ['Bạn duyệt', 'Your approval'], nOrch: ['Orchestrator', 'Orchestrator'],
  nCode: ['Viết code', 'Write code'], nPw: ['Playwright', 'Playwright'], nRev: ['Review', 'Review'],
  nOut: ['Áp dụng, xuất', 'Apply, export'],
  kAgents: ['subagent ×{n}', 'subagent ×{n}'], kHuman: ['người', 'human'], kModel: ['gọi model', 'model call'],
  kCode: ['code chạy', 'code runs'], kSub: ['subagent', 'subagent'], kWorker: ['worker{n}', 'worker{n}'], kOrch: ['điều phối', 'coordinates'],

  step0: ['Cấu hình', 'Settings'], step1: ['Phân tích repo', 'Analyze repos'], step2: ['Yêu cầu', 'Requirement'],
  step3: ['Spec', 'Spec'], step4: ['Test case', 'Test cases'], step5: ['Orchestrator', 'Orchestrator'],
  step6: ['Viết code', 'Write code'], step7: ['Bằng chứng', 'Evidence'], step8: ['Review', 'Review'],
  step9: ['Xuất file', 'Export'],

  waiting: ['chờ', 'waiting'], yourTurn: ['chờ bạn', 'your turn'], running: ['đang chạy', 'running'],
  paused: ['tạm dừng', 'paused'], tokens: ['{n} token', '{n} tokens'], totalTokens: ['Tổng token', 'Total tokens'],
  cap: ['trần {n}', 'limit {n}'], lost: ['gồm {n} chạy dở', 'includes {n} from discarded attempts'],

  status: ['Trạng thái', 'Status'], notStarted: ['Chưa chạy', 'Not started'], stWaitAnswer: ['Chờ bạn trả lời', 'Waiting for your answers'],
  stWaitApprove: ['Chờ bạn duyệt', 'Waiting for your approval'], stWaitApply: ['Chờ bạn quyết định', 'Waiting for your decision'],
  stDone: ['Đã xong', 'Finished'], stStopped: ['Đã dừng', 'Stopped'], stError: ['Lỗi', 'Error'], stInterrupted: ['Bị ngắt', 'Interrupted'],
  aRepo: ['Đọc {n}', 'Read {n}'], aSpec: ['Spec', 'Spec'], aTc: ['Test case', 'Test cases'], aCode: ['Viết code', 'Write code'], aOrch: ['Orchestrator', 'Orchestrator'], aWorker: ['Code {n}', 'Code {n}'],
  aRev: ['Review', 'Review'], done: ['xong', 'done'], notCalled: ['chờ', 'waiting'],

  who: ['Workflow (code)', 'Workflow (code)'], whoYou: ['Việc của bạn', 'Your turn'],
  sayNew: ['Nhập một yêu cầu nhỏ rồi bấm Chạy.', 'Type a small requirement, then press Run.'],
  sayRun: ['Code quyết định bước nào chạy tiếp. Bạn có thể tạm dừng bất cứ lúc nào.', 'Code decides which step runs next. You can pause at any time.'],
  sayAnswer: ['Trả lời những câu mà tài liệu không nói đến.', 'Answer what the documents do not say.'],
  sayApprove: ['Đọc, rồi duyệt. Duyệt xong thì file test bị khoá.', 'Read, then approve. The test file is locked afterwards.'],
  sayApply: ['Đọc bằng chứng và review rồi quyết định áp dụng.', 'Check the evidence and the review, then decide whether to apply.'],
  sayDone: ['Hết luồng. Mở các tab để xem MCP, RAG, Skill, Trace, Lịch sử.', 'Finished. Open the tabs for MCP, RAG, Skills, Trace and History.'],
  sayStopped: ['Đổi model hoặc tăng trần nếu cần, rồi chạy tiếp. Các bước đã xong giữ nguyên.', 'Change the model or raise the limit if needed, then resume. Finished steps are kept.'],

  newRun: ['Yêu cầu mới', 'New requirement'], reqLabel: ['Yêu cầu', 'Requirement'],
  reqExample: ['Đăng nhập bằng email và mật khẩu, khoá tài khoản sau 5 lần nhập sai.', 'Sign in with email and password, lock the account after 5 failed attempts.'],
  useRepos: ['Chạy trên bản sao của: {n}', 'Runs on copies of: {n}'], start: ['Chạy', 'Run'], useExample: ['Điền ví dụ', 'Use the example'],
  pause: ['Tạm dừng', 'Pause'], resume: ['Chạy tiếp', 'Resume'], fresh: ['Yêu cầu mới', 'New requirement'],
  noServer: ['Chưa kết nối được máy chủ. Chạy python -m app.main rồi tải lại trang.', 'Cannot reach the server. Run python -m app.main, then reload.'],
  live: ['Đang diễn ra', 'What is happening'], nothingYet: ['Chưa có sự kiện.', 'No events yet.'],

  spec: ['Spec', 'Spec'], missing: ['Câu hỏi còn thiếu', 'Open questions'], convention: ['quy ước: {n}', 'conventions: {n}'],
  notFound: ['không tìm thấy', 'not found'], waitAnswer: ['chờ bạn trả lời', 'waiting for your answer'],
  other: ['Câu trả lời khác', 'Another answer'], send: ['Gửi trả lời', 'Send answer'], answered: ['đã trả lời', 'answered'],

  cases: ['Test case', 'Test cases'], id: ['Mã', 'ID'], requirement: ['Yêu cầu', 'Requirement'], scenario: ['Tình huống', 'Scenario'],
  expected: ['Kết quả mong đợi', 'Expected result'], onPage: ['Trên trang', 'On the page'], apiOnly: ['chỉ API', 'API only'],
  advance: ['tua {n} phút', 'advance {n} min'], testFile: ['File test', 'Test file'], notApproved: ['Chưa duyệt: agent chưa được viết code.', 'Not approved: the agent may not write code yet.'],
  approve: ['Duyệt spec và test case', 'Approve spec and tests'], reject: ['Không duyệt', 'Reject'], locked: ['Đã duyệt. File test đã khoá.', 'Approved. The test file is locked.'],

  evidence: ['Bằng chứng: ảnh Playwright', 'Evidence: Playwright screenshots'], before: ['Trước khi sửa', 'Before the fix'],
  after: ['Sau khi sửa', 'After the fix'], pass: ['Đạt', 'Pass'], fail: ['Trượt', 'Fail'], notTried: ['chưa thử', 'not tried'],
  compare: ['Bấm một ca để so trước và sau khi sửa.', 'Click a case to compare before and after.'], close: ['Đóng', 'Close'],
  caught: ['Cùng một test, trượt trên bản lỗi và đạt trên bản sửa: test này bắt được lỗi.', 'Same test, fails on the buggy code and passes on the fix: this test catches the bug.'],
  review: ['Review', 'Review'], noFindings: ['Không có nhận xét.', 'No findings.'], diff: ['Diff', 'Diff'],
  apply: ['Áp dụng diff', 'Apply diff'], skipApply: ['Không áp dụng', 'Do not apply'],
  applied: ['Đã áp dụng vào repo gốc', 'Applied to the original repos'], notApplied: ['Không áp dụng vào repo gốc', 'Not applied to the original repos'],

  sevHigh: ['cao', 'high'], sevMid: ['vừa', 'medium'], sevLow: ['thấp', 'low'],
  toOtherLang: ['Đổi sang tiếng Anh', 'Switch to Vietnamese'],
  toDark: ['Chuyển sang nền tối', 'Switch to dark mode'], toLight: ['Chuyển sang nền sáng', 'Switch to light mode'],
  severity: ['Mức', 'Severity'], file: ['File', 'File'], comment: ['Nhận xét', 'Comment'],
  files: ['File xuất', 'Exported files'], report: ['Báo cáo (report.docx)', 'Report (report.docx)'],
  sheets: ['Test case và token (test-cases.xlsx)', 'Test cases and tokens (test-cases.xlsx)'], patch: ['diff.patch', 'diff.patch'],
  usage: ['Token và thời gian từng bước', 'Tokens and time per step'], step: ['Bước', 'Step'], model: ['Model', 'Model'],
  effort: ['Effort', 'Effort'], tokensCol: ['Token', 'Tokens'], seconds: ['Giây', 'Seconds'], total: ['Tổng', 'Total'],

  caps: ['Model và giới hạn token', 'Models and token limits'], kind: ['Loại', 'Type'], modelYou: ['Model (bạn chọn)', 'Model (your choice)'],
  capStep: ['Trần token', 'Token limit'], wholeRun: ['Cả lần chạy', 'Whole run'], noCap: ['không đặt', 'none'],
  customModel: ['Model khác (nhập ID)', 'Other model (enter ID)'], modelId: ['Mã model riêng cho {n}', 'Custom model ID for {n}'],
  capHint: ['Trước mỗi lượt gọi, hệ thống ước tính token. Vượt trần thì tạm dừng và hỏi bạn.', 'Before every call the system estimates the tokens. Over the limit it pauses and asks you.'],
  cfgHint: ['Áp dụng cho lần chạy mới và khi bấm Chạy tiếp.', 'Applies to new runs and when you resume.'],
  rRepo: ['Đọc repo', 'Read repo'], rSpec: ['Spec', 'Spec'], rTc: ['Test case', 'Test cases'], rOrch: ['Orchestrator', 'Orchestrator'],
  rCode: ['Viết code', 'Write code'], rRev: ['Review', 'Review'],
  dRepo: ['subagent, mỗi repo một cái', 'subagent, one per repo'], dSpec: ['gọi model, tra RAG', 'model call, searches RAG'],
  dTc: ['gọi model, dùng skill', 'model call, uses a skill'], dOrch: ['chia việc, giao lại', 'splits work, hands back'],
  dCode: ['worker, có vòng tự sửa', 'worker with a self-fix loop'], dRev: ['subagent độc lập', 'independent subagent'],

  repos: ['Repo đã kết nối', 'Connected repos'], readOnly: ['Chỉ đọc; agent làm việc trên bản sao', 'Read only; agents work on a copy'],
  overview: ['Tổng quan dự án', 'Project overview'], notAnalyzed: ['Chưa phân tích.', 'Not analyzed yet.'],

  agent: ['Agent con', 'Agent'], receives: ['Nhận', 'Receives'], toolsPerm: ['Tool và quyền', 'Tools and permissions'], returns: ['Trả về', 'Returns'],
  subRepoIn: ['Đường dẫn repo', 'Repo path'], subRepoTools: ['list, read, search; chỉ đọc', 'list, read, search; read only'], subRepoOut: ['Stack, cách test, file nguồn', 'Stack, test command, sources'],
  subSpecIn: ['Yêu cầu, overview', 'Requirement, overview'], subSpecTools: ['docs.search', 'docs.search'], subSpecOut: ['Spec có trích nguồn, câu hỏi', 'Cited spec, questions'],
  subTcIn: ['Spec', 'Spec'], subTcTools: ['list, read, search', 'list, read, search'], subTcOut: ['Test case, file pytest', 'Test cases, pytest file'],
  subCodeIn: ['Bản giao việc, spec', 'Task, spec'], subCodeTools: ['read; write trong phạm vi', 'read; write inside its scope'], subCodeOut: ['Diff, kết quả test', 'Diff, test results'],
  subRevIn: ['Spec, diff, kết quả test', 'Spec, diff, test results'], subRevTools: ['read; không thấy hội thoại viết code', 'read; never sees the coding chat'], subRevOut: ['Lỗi kèm mức độ', 'Findings with severity'],
  order: ['Thứ tự chạy (giây máy, không tính lúc chờ bạn)', 'Order of work (machine seconds, excluding waiting for you)'],

  orchTitle: ['Orchestrator: chia việc, theo dõi, gộp kết quả', 'Orchestrator: split, watch, merge'], worker: ['Worker', 'Worker'],
  goal: ['Mục tiêu', 'Goal'], writes: ['Được ghi', 'May write'], noPlan: ['Chưa lập kế hoạch.', 'No plan yet.'],
  runsCol: ['Lượt làm', 'Runs'], refused: ['Bản giao việc bị từ chối', 'Refused plan'],
  subOrchIn: ['Spec, test case, overview, danh sách file', 'Spec, test cases, overview, file list'], subOrchTools: ['không có tool; code kiểm kế hoạch', 'no tools; code checks the plan'], subOrchOut: ['Bản giao việc từng worker', 'One brief per worker'],
  lWorkers: ['Số worker tối đa', 'Max workers'], lDepth: ['Độ sâu giao việc', 'Delegation depth'], lSameFile: ['Hai worker ghi cùng một file', 'Two workers writing one file'], lRefuse: ['Từ chối kế hoạch', 'Plan refused'],
  complexity: ['Độ phức tạp', 'Complexity'], level_low: ['Đơn giản', 'Simple'], level_mid: ['Vừa', 'Medium'], level_high: ['Phức tạp', 'Complex'],
  useSuggestion: ['Dùng model gợi ý', 'Use the suggested models'], suggestionOn: ['Đang dùng gợi ý', 'Suggestion in use'], why: ['Vì sao và gợi ý gì', 'Why, and what is suggested'],
  signal: ['Dấu hiệu', 'Signal'], found: ['Thấy gì', 'Found'], points: ['Điểm', 'Points'], suggested: ['Model gợi ý', 'Suggested model'], yes: ['Có', 'Yes'], no: ['Không', 'No'],
  sig_repos: ['Số repo phải xét', 'Repos to consider'], sig_sensitive: ['Vùng nhạy cảm (đăng nhập, mật khẩu, tiền, quyền)', 'Sensitive area (login, password, money, permissions)'],
  sig_behaviours: ['Số ý trong yêu cầu', 'Clauses in the request'], sig_tests: ['Đã có test', 'Has tests'], sig_files: ['Số file mã nguồn', 'Source files'],
  limits: ['Giới hạn do code giữ', 'Limits enforced by code'], limit: ['Giới hạn', 'Limit'], value: ['Giá trị', 'Value'],
  lMinutes: ['Số phút chạy tối đa mỗi lần', 'Max minutes per start'], lTurns: ['Lượt model tối đa mỗi agent', 'Max model turns per agent'], lSame: ['Cùng một lệnh bao nhiêu lần thì dừng', 'Identical call that stops the agent'],
  lFixes: ['Giao lại để tự sửa tối đa', 'Max hand-backs'], lModel: ['Số lần thử gọi model', 'Model call attempts'],

  mcpTitle: ['MCP server đã kết nối: repo (stdio), playwright (stdio)', 'Connected MCP servers: repo (stdio), playwright (stdio)'],
  server: ['Server', 'Server'], tool: ['Tool', 'Tool'], permission: ['Quyền', 'Permission'], scope: ['Phạm vi', 'Scope'], calls: ['Lần gọi', 'Calls'],
  sRead: ['Đọc trong bản sao của các repo', 'Read inside the copy of the repos'], sWrite: ['Chỉ trong bản sao, trừ file test đã duyệt', 'Only in the copy, never the approved test file'],
  sDelete: ['Không agent nào được xoá', 'No agent may delete'], sApply: ['Ghi vào repo gốc, cần bạn đồng ý', 'Writes the original repo, needs your consent'],
  sTest: ['Chạy test đã duyệt', 'Run approved tests'], sShot: ['Chụp ảnh bằng chứng', 'Take evidence screenshots'], recent: ['Lời gọi gần nhất', 'Latest calls'],

  docStore: ['Kho tài liệu', 'Documents'], ragHow: ['Cắt theo tiêu đề, giữ file và số dòng. Tìm theo từ khoá (BM25), lấy tối đa 3 đoạn; không đủ liên quan thì trả "không tìm thấy".', 'Split by heading, keeping file and line. Keyword search (BM25), at most 3 passages; if nothing is relevant enough the answer is "not found".'],
  queries: ['Truy vấn của lần chạy', 'Queries of this run'], query: ['Truy vấn', 'Query'], result: ['Kết quả', 'Result'],
  noQueries: ['Chưa có truy vấn. RAG chạy ở bước Spec.', 'No queries yet. RAG runs in the Spec step.'],
  cited: ['Đoạn được trích trong spec (đã kiểm khớp nguyên văn)', 'Passages quoted by the spec (checked word for word)'],

  skills: ['Skill của dự án', 'Project skills'], desc: ['Mô tả (dùng để chọn skill)', 'Description'], loaded: ['Đã nạp', 'Loaded'], notLoaded: ['Chưa nạp', 'Not loaded'],
  skillHint: ['Lúc khởi động chỉ có tên và mô tả. Nội dung chỉ nạp khi bước cần đến.', 'Only names and descriptions are read at startup. The body loads when a step needs it.'],

  traceTitle: ['Trace {n} sự kiện; dòng đỏ là bị chặn, lỗi hoặc tạm dừng', '{n} trace events; red lines were blocked, failed or paused'],
  runs: ['Các lần chạy', 'Runs'], noRuns: ['Chưa có lần chạy nào.', 'No runs yet.'], open: ['Mở', 'Open'], from: ['Chạy lại từ đây', 'Rerun from here'],
  sFinished: ['Đã xong', 'Finished'], sStoppedHere: ['Đang dở', 'Unfinished'], sNot: ['Chưa chạy', 'Not started'],
  resumeTitle: ['Chạy lại từ bước {n}', 'Resume from step: {n}'], kept: ['Đã xong, giữ lại', 'Done, kept'], redo: ['Chạy lại bước này', 'Run again'],
  resetHint: ['Trạng thái được lưu sau mỗi bước. Bản sao repo được đưa về đúng đầu bước trước khi chạy lại.', 'State is saved after every step. The repo copy is reset to the start of the step first.'],
  rejected: ['Bạn đã không duyệt test case. Chạy tiếp sẽ sinh lại.', 'You rejected the test cases. Resuming generates them again.'],

  archHarness: ['chương trình bao quanh model: giới hạn lượt, token, thời gian; chọn model; quyền allow, ask, deny; retry; trace', 'the program around the model: turn, token and time limits; model choice; allow, ask, deny; retry; trace'],
  archFlow: ['code quyết định bước nào chạy tiếp, model không được nhảy bước', 'code decides the next step, the model cannot skip ahead'],
  concept: ['Khái niệm', 'Concept'], here: ['Phân biệt trong dự án này', 'What it means here'],
  cWorkflow: ['Thứ tự cố định, viết bằng code', 'A fixed order written in code'],
  cAgent: ['Model tự chọn tool tiếp theo trong vòng lặp; mỗi subagent có ngữ cảnh riêng', 'The model picks the next tool in a loop; each subagent has its own context'],
  cOrch: ['Model chọn repo phải sửa và giao việc; code kiểm kế hoạch rồi mới cho worker chạy', 'A model picks the repos and assigns work; code checks the plan first'],

  eRun: ['bắt đầu từ bước {n}', 'started from step: {n}'], eStep: ['bắt đầu bước {n}', 'step started: {n}'],
  eStepEnd: ['kết thúc bước, {n}', 'step ended, {n}'], eModel: ['gọi model, +{n} token', 'model call, +{n} tokens'], eModelErr: ['gọi model lỗi: {n}', 'model call failed: {n}'],
  eBlocked: ['chặn {n}', 'blocked {n}'], eToolErr: ['lỗi: {n}', 'error: {n}'], eReject: ['trả kết quả lại cho model: {n}', 'output sent back to the model: {n}'],
  eRag: ['tra "{n}"', 'searched "{n}"'], eSkill: ['nạp skill {n}', 'loaded skill {n}'], eAsk: ['chờ bạn: {n}', 'waiting for you: {n}'], eHuman: ['bạn trả lời: {n}', 'you answered: {n}'],
  ePytest: ['pytest: {n} đạt', 'pytest: {n} passed'], eBrowser: ['trình duyệt: {n} đạt', 'browser: {n} passed'], eRunEnd: ['kết thúc: {n}', 'run ended: {n}'],
} as const

export type Key = keyof typeof DICT
export type T = (key: Key, n?: string | number) => string

const Context = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: T; num: (n: number) => string; sv: (value: string) => string } | null>(null)

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem('lang') === 'en' ? 'en' : 'vi'))
  useEffect(() => {
    localStorage.setItem('lang', lang)
    document.documentElement.lang = lang
    document.title = DICT.title[lang === 'vi' ? 0 : 1]
  }, [lang])
  const t: T = (key, n = '') => DICT[key][lang === 'vi' ? 0 : 1].replace('{n}', String(n))
  const num = (n: number) => n.toLocaleString(lang === 'vi' ? 'vi-VN' : 'en-US')
  // chữ do máy chủ sinh ra (trace, lý do dừng, lỗi)
  const sv = (value: string) => serverText(value, lang)
  return <Context value={{ lang, setLang, t, num, sv }}>{children}</Context>
}

export function useI18n() {
  const value = useContext(Context)
  if (!value) throw new Error('thiếu I18nProvider')
  return value
}
