// The server writes traces, stop reasons and errors in English (the model reads them too). In VIE mode they are
// translated when shown. Text written by people and by the model is left as it is.
// No imports: test_ui.py runs this file directly with node to check every message.

type Rule = [RegExp, (...groups: string[]) => string]

const STEPS: Record<string, string> = {
  Settings: 'Cấu hình', 'Analyze repos': 'Phân tích repo', Requirement: 'Yêu cầu', 'Test cases': 'Test case',
  'Write code': 'Viết code', Evidence: 'Bằng chứng', Export: 'Xuất file',
}
const LEVELS: Record<string, string> = { simple: 'đơn giản', medium: 'vừa', complex: 'phức tạp' }
const SEVERITY: Record<string, string> = { high: 'cao', medium: 'vừa', low: 'thấp' }

const exact = (en: string, vi: string): Rule => [new RegExp(`^${en.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`), () => vi]

const RULES: Rule[] = [
  ...Object.entries(STEPS).map(([en, vi]) => exact(en, vi)),
  // stop reasons
  exact('paused by the user', 'người dùng tạm dừng'),
  exact('interrupted by the user', 'người dùng ngắt'),
  [/^used (\d+), the next call needs about (\d+), limit (\d+)$/, (used, need, cap) => `đã dùng ${used}, lượt kế cần chừng ${need}, trần ${cap}`],
  [/^this step used (\d+), the next call needs about (\d+), step limit (\d+)$/, (used, need, cap) => `bước này đã dùng ${used}, lượt kế cần chừng ${need}, trần của bước ${cap}`],
  [/^worked for more than (\d+) seconds$/, (n) => `đã chạy quá ${n} giây`],
  [/^(\S+) used up its (\d+) turns$/, (who, n) => `${who} hết ${n} lượt`],
  exact('the answer was cut off or refused, no tool was run', 'câu trả lời bị cắt hoặc từ chối, không chạy tool nào'),
  [/^(\S+) asked for the same (\S+) call (\d+) times$/, (who, tool, n) => `${who} xin ${tool} giống hệt ${n} lần`],
  exact('test cases not approved, rerun from step 4 to write them again', 'test case chưa được duyệt, chạy lại từ bước 4 để sinh lại'),
  [/^a person needs to answer: (.*)$/s, (what) => `cần người trả lời: ${text(what)}`],
  [/^answer (R\d+)$/, (id) => `trả lời ${id}`],
  exact('approve the spec and test cases', 'duyệt spec và test case'),
  exact('apply the diff to the original repos', 'áp dụng diff vào repo gốc'),
  exact('timed out', 'quá thời gian'),
  // trace lines
  [/^running from step (\d+): (.*)$/, (n, name) => `chạy từ bước ${n}: ${text(name)}`],
  [/^copy reset to the start of step (\d+) \((\w+)\), half-written files removed$/, (n, commit) => `bản sao về đầu bước ${n} (${commit}), bỏ file viết dở`],
  [/^copied (.*) to (.*)$/, (what, where) => `sao chép ${what} vào ${where}`],
  [/^requirement: (.*)$/s, (request) => `yêu cầu: ${request}`],
  [/^loaded skill (\S+)$/, (name) => `nạp skill ${name}`],
  [/^locked (\S+)$/, (path) => `khoá ${path}`],
  [/^(.*) Answer: (.*)$/s, (question, answer) => `${question} Trả lời: ${answer}`],
  [/^tests failing, self-fix (\d+)\/(\d+)(.*)$/s, (n, of, why) => `test chưa đạt, tự sửa lần ${n}/${of}` + why
    .replace(/the test file does not run back to/g, 'test không chạy, giao lại').replace(/back to/g, 'giao lại').replace(/unchanged:/g, 'giữ nguyên')],
  // orchestrator
  [/^complexity: (simple|medium|complex) \((\d+)\/(\d+)\)$/, (level, score, max) => `độ phức tạp: ${LEVELS[level]} (${score}/${max})`],
  [/^suggested model\/effort \(not applied\): (.*)$/, (picks) => `gợi ý model/effort (chưa áp dụng): ${picks}`],
  [/^plan accepted: (\d+) workers, no shared file$/, (n) => `kế hoạch hợp lệ: ${n} worker, không trùng file`],
  [/^assigned (\S+): writes (.*)$/, (who, paths) => `giao ${who}: ghi ${paths}`],
  [/^started: (.*)$/s, (goal) => `bắt đầu: ${goal}`],
  exact('done', 'xong'),
  exact('the plan needs at least one task', 'kế hoạch phải có ít nhất một việc'),
  [/^at most (\d+) workers, the plan has (\d+)$/, (max, n) => `tối đa ${max} worker, kế hoạch có ${n}`],
  [/^task (\d+): a worker cannot delegate \(depth (\d+)\), unknown fields: (.*)$/, (i, depth, extra) => `việc ${i}: worker không được giao tiếp (độ sâu ${depth}), trường lạ: ${extra}`],
  [/^task (\d+): no such repo (.*)$/, (i, repo) => `việc ${i}: không có repo ${repo}`],
  [/^task (\d+): the goal is missing$/, (i) => `việc ${i}: thiếu mục tiêu`],
  [/^task (\d+): no writable path given$/, (i) => `việc ${i}: chưa nêu được ghi ở đâu`],
  [/^task (\d+): may not write (.*)$/, (i, path) => `việc ${i}: không được ghi ${path}`],
  [/^tasks (\d+) and (\d+) both write (.*)$/, (a, b, path) => `việc ${a} và việc ${b} cùng ghi ${path}`],
  [/^task (\d+): no test case (.*)$/, (i, id) => `việc ${i}: không có test case ${id}`],
  [/^tests still failing after (\d+) self-fixes; you decide at step 9$/, (n) => `vẫn còn test trượt sau ${n} lần tự sửa; bạn quyết định ở bước 9`],
  [/^screenshots in (\S+); failed before and passed after: NONE \(the tests prove nothing yet\)$/, (folder) => `ảnh ở ${folder}; trượt trước, đạt sau: KHÔNG CÓ (test chưa chứng minh được gì)`],
  [/^screenshots in (\S+); failed before and passed after: (.*)$/, (folder, cases) => `ảnh ở ${folder}; trượt trước, đạt sau: ${cases}`],
  [/^exported (.*) to (\S+)$/, (files, folder) => `đã xuất ${files} trong ${folder}`],
  [/^WARNING: tests are failing \(pytest failed (\d+), on the page failed (\d+)\)\.$/, (a, b) => `CHÚ Ý: test chưa đạt (pytest trượt ${a}, trên trang trượt ${b}).`],
  [/^(\S+) failed \(attempt (\d+)\): (.*)$/s, (tool, n, why) => `${tool} hỏng (lần ${n}): ${text(why)}`],
  [/^pytest: (\d+) passed, (\d+) failed \(exit (-?\d+)\)(.*)$/s, (a, b, code, rest) => `pytest: ${a} đạt, ${b} trượt (exit ${code})${rest}`],
  [/^browser, (before|after) the change: (\d+)\/(\d+) passed(?:, failed (.*))?$/, (when, a, b, failed) =>
    `trình duyệt, ${when === 'before' ? 'trước' : 'sau'} khi sửa: ${a}/${b} đạt${failed ? `, trượt ${failed}` : ''}`],
  exact('original repos', 'repo gốc'),
  // permissions and tool errors
  exact('delete and deploy are forbidden', 'xoá và deploy bị cấm'),
  exact('this agent was not given that tool', 'agent này không được cấp tool đó'),
  exact('writing to the original repos needs your approval', 'ghi vào repo gốc cần bạn đồng ý'),
  exact('the path is outside the copy', 'đường dẫn nằm ngoài bản sao'),
  exact('approved test file, it cannot be changed', 'file test đã duyệt, không được sửa'),
  [/^outside the writable scope \((.*)\)$/, (scope) => `ngoài phạm vi được ghi (${scope === 'none' ? 'không có' : scope})`],
  exact('you declined', 'bạn không đồng ý'),
  [/^(\S+) needs exactly these text arguments: (.*)$/, (tool, args) => `${tool} cần đúng các tham số chữ: ${args}`],
  [/^the path is outside the copy: (.*)$/, (path) => `đường dẫn nằm ngoài bản sao: ${path}`],
  [/^no such file: (.*)$/, (path) => `không có file: ${path}`],
  [/^not found: (.*)$/, (path) => `không có: ${path}`],
  [/^the diff deletes a file, not applied: (.*)$/, (path) => `diff có xoá file, không áp dụng: ${path}`],
  [/^the original changed since it was copied, not applied: (.*)$/, (path) => `repo gốc đã khác lúc sao chép, không áp dụng: ${path}`],
  [/^version must be before or after: (.*)$/, (v) => `version phải là before hoặc after: ${v}`],
  [/^no screenshot for (\S+) \((\w+)\): run run_tests first$/, (id, v) => `không có ảnh cho ${id} (${v}): chạy run_tests trước`],
  exact('not found', 'không tìm thấy'),
  [/^search "(.*)": (.*)$/s, (query, found) => `tra "${query}": ${found === 'not found' ? 'không tìm thấy' : found}`],
  // rejected model results
  [/^result has the wrong shape: (.*)$/s, (why) => `kết quả sai khuôn: ${why}`],
  exact('no tool was called; call submit when done', 'chưa gọi tool nào; xong việc thì phải gọi submit'),
  [/^missing (stack|test_command|role|verdict|summary)$/, (field) => `thiếu ${field}`],
  [/^no file (\S+) \(paths start at the copy root\)$/, (path) => `không có file ${path} (đường dẫn tính từ gốc bản sao)`],
  [/^(\S+) has no line (\d+)$/, (path, line) => `${path} không có dòng ${line}`],
  [/^badly formed code: (.*)$/, (id) => `mã sai khuôn: ${id}`],
  [/^duplicate code (.*)$/, (id) => `trùng mã ${id}`],
  exact('no requirement yet', 'chưa có yêu cầu nào'),
  exact('at most 5 questions', 'tối đa 5 câu hỏi'),
  [/^no such document (.*)$/, (name) => `không có tài liệu ${name}`],
  exact('the quote is missing', 'thiếu đoạn trích'),
  [/^the quote does not match (\S+) line (\S+): (.*)$/s, (path, line, quote) => `đoạn trích không khớp nguyên văn ${path} dòng ${line}: ${quote}`],
  [/^badly formed test code: (.*)$/, (id) => `mã test sai khuôn: ${id}`],
  [/^duplicate (TC-\S+)$/, (id) => `trùng ${id}`],
  [/^(\S+) points to a missing requirement: (.*)$/, (id, req) => `${id} trỏ tới yêu cầu không có: ${req}`],
  [/^no test yet for (\S+)$/, (id) => `chưa có test cho ${id}`],
  exact('1 to 12 test cases are needed', 'cần 1 đến 12 test case'),
  exact('at least one test case must be runnable on the login page', 'cần ít nhất một test case thử được trên trang đăng nhập'),
  [/^syntax error in the test file at line (\d+)$/, (line) => `file test sai cú pháp ở dòng ${line}`],
  [/^function (\S+) is missing for (\S+)$/, (name, id) => `thiếu hàm ${name} cho ${id}`],
  exact('the test file must build the app with create_app', 'file test phải tạo app bằng create_app'),
  exact('a login step needs email, password and times from 1 to 10', 'bước login cần email, password và times từ 1 đến 10'),
  exact('a step is either login, or advance with minutes from 1 to 1440', 'bước chỉ là login, hoặc advance với minutes từ 1 đến 1440'),
  exact('the actions must end with login and have an expected message', 'thao tác phải kết thúc bằng login và có message mong đợi'),
  exact('no file written yet; use repo.write_file before submit', 'chưa ghi file nào; dùng repo.write_file rồi mới submit'),
  [/^severity must be high, medium or low: (.*)$/, (value) => `mức độ phải là cao, vừa hoặc thấp: ${value}`],
  exact('this step only has the submit tool', 'bước này chỉ có tool submit'),
  // CLI, git, browser
  [/^command 'claude' not found: .*$/, () => "không tìm thấy lệnh 'claude': cài CLI, đăng nhập, hoặc đặt biến CLAUDE_BIN"],
  [/^the CLI returned no JSON \(exit (\S+)\): (.*)$/s, (code, why) => `CLI không trả JSON (exit ${code}): ${why}`],
  [/^the CLI reported an error \(([^)]*)\): (.*)$/s, (kind, why) => `CLI báo lỗi (${kind}): ${why}`],
  exact('the CLI reported no token count, so the limit cannot be enforced', 'CLI không báo số token nên không giữ được trần token'),
  exact('the CLI returned no structured output', 'CLI không trả structured output'),
  [/^git (\S+) failed: (.*)$/s, (command, why) => `git ${command} lỗi: ${why}`],
  [/^not a copy under runs\/<id>\/workspace\/: (.*)$/, (folder) => `không phải bản sao trong runs/<id>/workspace/: ${folder}`],
  exact('git points at another repository, stopping', 'git đang trỏ sang repo khác, dừng lại'),
  [/^the API did not start: (.*)$/s, (why) => `không khởi động được API: ${why}`],
  [/^error: (.*)$/s, (why) => `lỗi: ${why}`],
  // web API
  [/^you can only rerun from step 1 to (\d+)$/, (n) => `chỉ chạy lại được từ bước 1 đến ${n}`],
  exact('no step to rerun yet', 'chưa có bước nào để chạy lại'),
  [/^no such step (.*)$/, (role) => `không có bước ${role}`],
  exact('origin not allowed', 'origin không hợp lệ'),
  exact('no such run', 'không có lần chạy này'),
  exact('the state cannot be read yet', 'chưa đọc được trạng thái'),
  [/^(\S+) is running, wait or pause it$/, (id) => `đang chạy ${id}, hãy chờ hoặc tạm dừng`],
  exact('the run is finished; pick a step to rerun', 'lần chạy đã xong; chọn một bước để chạy lại'),
  exact('this question is no longer waiting', 'câu hỏi này không còn chờ trả lời'),
  exact('this run is not running', 'lần chạy này không đang chạy'),
  exact('no such file', 'không có file này'),
  // project overview: only the labels
  [/^Run tests: (.*)$/s, (rest) => `Chạy test: ${rest}`],
  [/^Role: (.*)$/s, (rest) => `Vai trò: ${rest}`],
  [/^Missing: (.*)$/s, (rest) => `Còn thiếu: ${rest}`],
  // the spec and test case dump in the trace: only the labels added by code, the model's text stays
  [/^(spec:\n.*)$/s, (dump) => dump.replace(/\ntest file: /, '\nfile test: ').replace(/on the page: /g, 'trên trang: ')
    .replace(/not tried on the page/g, 'không thử qua trang').replace(/skip ([\d.]+) minutes/g, 'tua $1 phút')],
  [/^\[(high|medium|low)\] (.*)$/s, (level, rest) => `[${SEVERITY[level]}] ${rest}`],
  // code prefix ("token_budget: …", "PermissionError: …", "TC-01: …") followed by the sentence to translate
  [/^(Error executing tool \S+|[A-Za-z0-9_.\-/]+): (.*)$/s, (prefix, rest) => `${prefix}: ${text(rest)}`],
]

function match(value: string): string | null {
  for (const [pattern, to] of RULES) {
    const found = pattern.exec(value)
    if (found) return to(...found.slice(1))
  }
  return null
}

function text(value: string): string {
  // several errors are joined with "; ": translate each, without cutting a sentence that already has one
  for (let at = value.indexOf('; '); at >= 0; at = value.indexOf('; ', at + 2)) {
    const head = match(value.slice(0, at))
    const tail = value.slice(at + 2)
    if (head !== null && text(tail) !== tail) return `${head}; ${text(tail)}`
  }
  return match(value) ?? value
}

export function serverText(value: string, lang: 'vi' | 'en'): string {
  if (lang === 'en' || !value) return value
  return value === 'you' ? 'bạn' : text(value.trim())
}
