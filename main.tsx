import {
  Layers,
  FlaskConical,
  CircleAlert,
  CircleCheck,
  FileCheck2,
} from "lucide-react";
import { Headers } from "./Report";
import { Suggestions } from "./Suggestions";
import { Automatic } from "./Automatic";
import { Trace } from "./Trace";
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Network,
  Folders,
  FileText,
  ListChecks,
  ClipboardCheck,
  Plus,
  Moon,
  Sun,
  Languages,
  HardDrive,
  Check,
  Archive,
  ArrowRight,
  Search,
  Folder,
  ChevronRight,
  X,
  History,
  Pencil,
  RotateCcw,
} from "lucide-react";
import "./style.css";

type Project = { id: number; name: string; target: string; archived: number };
export type Item = {
  id: number;
  project: number;
  kind: "R" | "C";
  previous: number | null;
  req: number | null;
  approved: string | null;
  created: string;
  data: Record<string, string>;
};
export type Run = {
  presence: Record<string, boolean> | null;
  mode: string | null;
  duration_ms: number | null;
  evidence: number;
  plan: number | null;
  defect: number | null;
  id: number;
  item: number;
  status: string;
  actual: string;
  environment: string;
  created: string;
};
export type State = {
  plans: { id: number; project: number; created: string }[];
  scope: { plan: number; item: number }[];
  defects: {
    id: number;
    failure: number;
    severity: string;
    reproduction: string;
    evidence: string;
    closed: string | null;
  }[];
  projects: Project[];
  items: Item[];
  runs: Run[];
};
type Editor = {
  failure?: Run;
  defect?: number;
  type: "generate" | "report" | "P" | "R" | "C" | "run" | "review";
  item?: Item;
  project?: Project;
};
const icons = [Folders, FileText, ListChecks, ClipboardCheck, Network];
function App() {
  const [en, setEn] = useState(localStorage.lang === "en");
  const [dark, setDark] = useState(localStorage.theme === "dark");
  const t = (ko: string, english: string) => (en ? english : ko);
  const [db, setDb] = useState<State>({
    plans: [],
    scope: [],
    defects: [],
    projects: [],
    items: [],
    runs: [],
  });
  const [pid, setPid] = useState(Number(localStorage.pid));
  const [page, setPage] = useState(0);
  const [past, setPast] = useState(false);
  const [query, setQuery] = useState("");
  const [editor, setEditor] = useState<Editor>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const p =
    db.projects.find((v) => v.id === pid) ??
    db.projects.find((v) => !v.archived);
  const all = db.items.filter((v) => v.project === p?.id);
  const superseded = new Set(all.map((v) => v.previous));
  const current = all.filter((v) => !superseded.has(v.id));
  const reqs = current.filter((v) => v.kind === "R");
  const cases = current.filter((v) => v.kind === "C");
  const runs = db.runs.filter((v) => all.some((i) => i.id === v.item));
  const ready = (i: Item) =>
    i.approved && !superseded.has(i.req) && !superseded.has(i.id);
  const approved = cases.filter(ready);
  const pages = [
    t("프로젝트", "Projects"),
    t("요구사항", "Requirements"),
    t("테스트케이스", "Test cases"),
    t("시험 기록", "Test runs"),
    t("추적표", "RTM"),
  ];
  const actions = [
    t("새 프로젝트", "New project"),
    t("요구사항 등록", "Add requirement"),
    t("케이스 작성", "New case"),
    t("결과 기록", "Record result"),
  ];
  const categories = {
    functional: t("기능", "Functional"),
    quality: t("비기능", "Non-functional"),
    constraint: t("제약", "Constraint"),
  };
  const fields = {
    acceptance: t("인수 기준", "Acceptance criteria"),
    conditions: t("사전 조건", "Preconditions"),
    inputs: t("입력 데이터", "Inputs"),
    steps: t("시험 절차", "Steps"),
    expected: t("기대결과", "Expected result"),
  };
  const [filter, setFilter] = useState("");
  const go = (n: number) => {
    setFilter("");
    setPage(n);
    setPast(false);
    setQuery("");
    setError("");
  };
  const select = (id: number) => {
    localStorage.pid = id;
    setPid(id);
    go(1);
  };
  const open = (e: Editor) => {
    setError("");
    setEditor(e);
  };
  const find = (id: number) => all.find((i) => i.id === id)!;
  const label = (i: Item) => i.kind + "-" + String(i.id).padStart(3, "0");
  const match = (s: string) =>
    s.toLowerCase().includes(query.trim().toLowerCase());
  const projects = db.projects.filter(
    (v) => !!v.archived === past && match(v.name + " " + v.target),
  );
  const rows = (past ? all : current).filter(
    (i) =>
      i.kind === (page === 1 ? "R" : "C") &&
      match(label(i) + " " + i.data.title),
  );
  const records = runs.filter(
    (r) =>
      (!filter || filter === r.status) &&
      match(r.status + " " + find(r.item).data.title + " " + r.actual),
  );
  const empty = ![projects, rows, rows, records, []][page].length;
  const Icon = icons[page];
  const disabled =
    (page > 0 && (!p || !!p.archived)) ||
    (page === 2 && !reqs.length) ||
    (page === 3 && !approved.length);
  const create = () =>
    open(
      (
        {
          0: { type: "P" },
          1: { type: "R" },
          2: { type: "C" },
          3: { type: "run" },
        } as Record<number, Editor>
      )[page],
    );
  const add = (
    <button className="primary" disabled={disabled} onClick={create}>
      <Plus />
      {actions[page]}
    </button>
  );
  async function refresh() {
    const res = await fetch("/api");
    if (!res.ok) throw Error();
    const data = await res.json();
    data.items.forEach((v: { data: string }) =>
      Object.assign(v, { data: JSON.parse(v.data) }),
    );
    for (const run of data.runs)
      run.presence = run.presence ? JSON.parse(run.presence) : null;
    setDb(data);
  }
  useEffect(() => {
    refresh().catch(() =>
      setError(t("데이터를 불러올 수 없습니다.", "Load failed.")),
    );
  }, []);
  useEffect(() => {
    document.documentElement.lang = localStorage.lang = en ? "en" : "ko";
    document.documentElement.dataset.theme = localStorage.theme = dark
      ? "dark"
      : "light";
  }, [en, dark]);
  useEffect(() => {
    if (editor) dialog.current?.showModal();
    else dialog.current?.close();
  }, [editor]);
  async function write(path: string, body: unknown) {
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/" + path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-VeriQA": "1" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        setError(
          res.status === 422
            ? t(
                "필수 입력값과 길이를 확인하세요.",
                "Check required fields and length.",
              )
            : t(
                "저장 실패. 최신 버전과 승인 상태를 확인하세요.",
                "Save failed. Check versions and approval.",
              ),
        );
        return;
      }
      const id = await res.json();
      await refresh();
      setEditor(undefined);
      setQuery("");
      if (path.startsWith("sample/")) {
        select(id);
        go(2);
      } else if (path === "projects") select(id);
      else if (path.includes("/generate/")) go(2);
      else if (path.includes("/run/")) go(3);
      else if (path.endsWith("/items")) setPast(false);
    } catch {
      setError(
        t(
          "연결 오류입니다. 새로고침 후 확인하세요.",
          "Connection error. Refresh to check.",
        ),
      );
    } finally {
      setBusy(false);
    }
  }
  const e = editor,
    item = e?.item,
    project = e?.project;
  function submit(form: HTMLFormElement) {
    const body = Object.fromEntries(new FormData(form));
    const prefix = p?.id + "/";
    switch (e?.type) {
      case "P":
        return write("projects" + (project ? "?pid=" + project.id : ""), {
          ...body,
          archived: !!project?.archived,
        });
      case "generate":
        return write(prefix + "generate/" + item!.id, {
          low: Number(body.low),
          high: Number(body.high),
          lang: en ? "en" : "ko",
        });
      case "report":
        return write(prefix + "failures/" + e.failure!.id, body);
      case "review":
        return write(prefix + "approve/" + item!.id, {});
      case "run":
        return write(prefix + "run/" + chosen, { ...body, defect: e.defect });
      default:
        return write(prefix + "items", {
          ...body,
          kind: e?.type,
          previous: item?.id,
        });
    }
  }
  const [runId, setRunId] = useState(0);
  const chosen =
    item?.id ??
    (approved.some((i) => i.id === runId) ? runId : approved[0]?.id);
  function details(i: Item) {
    return (
      <div className="details">
        {i.data.rationale && <p>{i.data.rationale}</p>}
        {i.req && (
          <p>
            {label(find(i.req))} · {find(i.req).data.title}
            <br /> {fields.acceptance} · {find(i.req).data.acceptance}
          </p>
        )}
        {Object.entries(fields).map(
          ([k, v]) =>
            i.data[k] && (
              <div key={k}>
                <b>{v}</b>
                <p>{i.data[k]}</p>
              </div>
            ),
        )}
      </div>
    );
  }
  const edit = t("수정", "Edit"),
    save = t("저장", "Save"),
    approve = t("승인", "Approve");
  const first = page === 0 && !db.projects.length;
  const liveIds = new Set(
    db.projects.filter((v) => !v.archived).map((v) => v.id),
  );
  const liveItems = db.items.filter((i) => liveIds.has(i.project));
  const retired = new Set(db.items.map((i) => i.previous));
  const pending = liveItems.filter(
    (i) =>
      i.kind === "C" &&
      !retired.has(i.id) &&
      (!i.approved || retired.has(i.req)),
  );
  const liveCases = new Set(
    liveItems.filter((i) => i.kind === "C").map((i) => i.id),
  );
  const liveRuns = new Set(
    db.runs.filter((r) => liveCases.has(r.item)).map((r) => r.id),
  );
  const issues = db.defects.filter((d) => !d.closed && liveRuns.has(d.failure));
  const practice = (
    <button
      className="outline"
      disabled={busy}
      onClick={() => write("sample/" + (en ? "en" : "ko"), {})}
    >
      <FlaskConical />
      {t("실습 프로젝트 만들기", "Create practice project")}
    </button>
  );
  const archive = t("보관함", "Archived"),
    history = t("이전 버전 포함", "Include history");
  return (
    <>
      <aside className="rail">
        <strong>
          <span className="logo">
            <Check />
          </span>
          VeriQA
        </strong>
        <select
          aria-label={t("프로젝트 선택", "Select project")}
          value={p?.id ?? ""}
          onChange={(ev) => select(+ev.target.value)}
        >
          <option value="" disabled>
            {t("프로젝트 선택", "Select project")}
          </option>
          {db.projects.map((v) => (
            <option key={v.id} value={v.id}>
              {v.name}
              {v.archived ? " · " + archive : ""}
            </option>
          ))}
        </select>
        <nav>
          {pages.map((name, n) => {
            const I = icons[n];
            return (
              <button
                key={n}
                disabled={n > 0 && !p}
                aria-current={page === n ? "page" : undefined}
                className={page === n ? "active" : ""}
                onClick={() => go(n)}
              >
                <I />
                {name}
              </button>
            );
          })}
        </nav>
        <small>
          <HardDrive /> {t("로컬 저장소", "Local storage")}
        </small>
      </aside>
      <main>
        <header>
          <span>
            {t("작업 공간", "Workspace")} <ChevronRight />{" "}
            {page ? p?.name : pages[0]}
          </span>
          <div>
            <button onClick={() => setEn(!en)}>
              <Languages />
              {en ? "한국어" : "EN"}
            </button>
            <button
              aria-label={t("테마 전환", "Toggle theme")}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
          </div>
        </header>
        <section>
          {page === 4 ? (
            <>
              {error && <p role="alert">{error}</p>}
              <Trace
                key={p?.id}
                db={db}
                pid={p!.id}
                items={all}
                runs={runs}
                t={t}
                disabled={busy || !!p?.archived || !approved.length}
                freeze={() => write(p!.id + "/plans", {})}
              />
            </>
          ) : (
            <>
              {first && error && <p role="alert">{error}</p>}
              {first ? (
                <div className="welcome">
                  <div className="intro">
                    <div className="copy">
                      <span className="kicker">VERIQA / LOCAL QA</span>
                      <h1>
                        {t("첫 시험을 시작하세요", "Start your first test")}
                      </h1>
                      <p>
                        {t(
                          "요구사항을 시험으로 연결하고, 실패한 이유와 재시험 결과를 한곳에서 확인하세요.",
                          "Connect requirements to tests and follow failures through to retesting.",
                        )}
                      </p>
                      <div className="launch">
                        {add}
                        {practice}
                      </div>
                    </div>
                    <div className="stack" aria-hidden="true">
                      <div className="ticket">
                        <FileCheck2 />
                        <i />
                        <i />
                        <i />
                        <i />
                      </div>
                      <div className="stamp">
                        <Check />
                      </div>
                    </div>
                  </div>
                  <div className="guide">
                    <h2>
                      {t(
                        "예약 서비스로 연습하기",
                        "Try the reservation example",
                      )}
                    </h2>
                    <p>
                      {t(
                        "실습 프로젝트에는 요구사항 1개와 미승인 사례 6개가 생성됩니다.",
                        "Practice with one requirement and six draft cases.",
                      )}
                    </p>
                    <div className="steps">
                      {[
                        [
                          FileText,
                          t("요구사항 확인", "Review scope"),
                          t(
                            "예약 인원은 1~6명입니다.",
                            "Bookings allow 1–6 guests.",
                          ),
                        ],
                        [
                          ListChecks,
                          t("사례 검토", "Review a case"),
                          t(
                            "7명 입력 시 거절되는지 기대결과를 확인하고 승인하세요.",
                            "Approve the case that expects 7 guests to be rejected.",
                          ),
                        ],
                        [
                          CircleCheck,
                          t("결과 확인", "Check results"),
                          t(
                            "계획을 확정하고 내장 API 시험을 실행하세요.",
                            "Freeze a plan and run the built-in API test.",
                          ),
                        ],
                      ].map(([I, title, desc], index) => {
                        const Glyph = I as typeof FileText;
                        return (
                          <div key={index}>
                            <span>
                              <Glyph />0{index + 1}
                            </span>
                            <b>{String(title)}</b>
                            <p>{String(desc)}</p>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>
              ) : (
                <>
                  <div className="heading">
                    <div>
                      <h1>{pages[page]}</h1>
                      <p>
                        {
                          [
                            t(
                              "시험 대상을 등록하고 프로젝트별로 품질 검증을 관리하세요.",
                              "Manage your QA work by project.",
                            ),
                            t(
                              "시험할 내용과 인수 기준을 정의하세요.",
                              "Define scope and acceptance criteria.",
                            ),
                            t(
                              "요구사항을 연결하고 실행 전 내용을 승인하세요.",
                              "Link requirements and approve before testing.",
                            ),
                            t(
                              "승인된 케이스의 수동 시험 결과를 기록하세요.",
                              "Record manual results for approved cases.",
                            ),
                          ][page]
                        }
                      </p>
                    </div>
                    {(!empty || query || past) && add}
                  </div>
                  {error && !e && <p role="alert">{error}</p>}
                  {page === 0 && (
                    <div className="overview">
                      {[
                        [Layers, pages[0], liveIds.size],
                        [
                          ListChecks,
                          t("승인 대기", "Awaiting approval"),
                          pending.length,
                        ],
                        [ClipboardCheck, pages[3], liveRuns.size],
                        [
                          CircleAlert,
                          t("미해결 결함", "Open defects"),
                          issues.length,
                        ],
                      ].map(([I, label, count], index) => {
                        const Glyph = I as typeof Layers;
                        return (
                          <div key={index}>
                            <Glyph />
                            <span>{String(label)}</span>
                            <b>{Number(count)}</b>
                          </div>
                        );
                      })}
                    </div>
                  )}
                  {page === 2 &&
                    p?.target === "demo://reservation" &&
                    cases.length > 0 &&
                    !p.archived && (
                      <div className="tip">
                        <FileCheck2 />
                        {!approved.length
                          ? t(
                              "사례의 상세 내용을 검토하고 승인하면 시험을 실행할 수 있습니다.",
                              "Review and approve a case to enable testing.",
                            )
                          : t(
                              "실행 전에 추적표에서 계획을 확정하면 결과가 집계됩니다.",
                              "Freeze a plan in RTM before testing to include results.",
                            )}
                      </div>
                    )}
                  <div className="toolbar">
                    <label className="search">
                      <Search />
                      <input
                        type="search"
                        value={query}
                        onChange={(ev) => setQuery(ev.target.value)}
                        placeholder={pages[page] + " " + t("검색", "· Search")}
                      />
                    </label>
                    {page === 3 && (
                      <select
                        className="outcome"
                        aria-label={t("판정 필터", "Filter status")}
                        value={filter}
                        onChange={(ev) => setFilter(ev.target.value)}
                      >
                        <option value="">
                          {t("전체 판정", "All results")}
                        </option>
                        {["PASS", "FAIL", "ERROR", "BLOCKED", "SKIPPED"].map(
                          (v) => (
                            <option key={v}>{v}</option>
                          ),
                        )}
                      </select>
                    )}
                    {page !== 3 && (
                      <button
                        className={past ? "active" : "outline"}
                        aria-pressed={past}
                        onClick={() => setPast(!past)}
                      >
                        {page ? <History /> : <Archive />}
                        {page ? history : archive}
                      </button>
                    )}
                  </div>
                  {empty ? (
                    <article className="empty">
                      {page === 0 && !query && !past ? (
                        <div className="art">
                          <div className="sheet">
                            <Check />
                            <hr />
                            <hr />
                          </div>
                          <div className="flap">✓</div>
                        </div>
                      ) : (
                        <Icon />
                      )}
                      <h2>
                        {query || filter
                          ? t("검색 결과가 없습니다", "No matches")
                          : past
                            ? t("항목이 없습니다", "No entries")
                            : [
                                t(
                                  "첫 프로젝트를 만들어 보세요",
                                  "Create your first project",
                                ),
                                t(
                                  "등록된 요구사항이 없습니다",
                                  "No requirements yet",
                                ),
                                t(
                                  "테스트케이스가 없습니다",
                                  "No test cases yet",
                                ),
                                t("시험 기록이 없습니다", "No results yet"),
                              ][page]}
                      </h2>
                      <p>
                        {query || filter
                          ? t(
                              "다른 검색어를 입력하세요.",
                              "Try a different search.",
                            )
                          : past
                            ? ""
                            : disabled
                              ? p?.archived
                                ? t(
                                    "보관된 프로젝트입니다.",
                                    "Archived project.",
                                  )
                                : page === 2
                                  ? t(
                                      "먼저 요구사항을 등록하세요.",
                                      "Add a requirement first.",
                                    )
                                  : t(
                                      "먼저 케이스를 승인하세요.",
                                      "Approve a case first.",
                                    )
                              : page === 0
                                ? t(
                                    "요구사항부터 시험 결과까지 한 곳에서 관리할 수 있습니다.",
                                    "Keep requirements, cases and results together.",
                                  )
                                : ""}
                      </p>
                      {!query && !past && !disabled && add}
                    </article>
                  ) : null}
                  {page === 0 &&
                    projects.map((v) => (
                      <article key={v.id}>
                        <div className="row">
                          <button
                            className="title"
                            onClick={() => select(v.id)}
                          >
                            <Folder />
                            {v.name}
                            <ArrowRight />
                          </button>
                          <div>
                            <button
                              disabled={busy}
                              onClick={() => open({ type: "P", project: v })}
                            >
                              <Pencil />
                              {edit}
                            </button>
                            <button
                              disabled={busy}
                              onClick={() =>
                                write("projects?pid=" + v.id, {
                                  name: v.name,
                                  target: v.target,
                                  archived: !v.archived,
                                })
                              }
                            >
                              {past ? <RotateCcw /> : <Archive />}
                              {past
                                ? t("복원", "Restore")
                                : t("보관", "Archive")}
                            </button>
                          </div>
                        </div>
                        <p>{v.target}</p>
                        <div className="project-summary">
                          <span>
                            {pages[1]}{" "}
                            {
                              db.items.filter(
                                (i) =>
                                  i.project === v.id &&
                                  i.kind === "R" &&
                                  !retired.has(i.id),
                              ).length
                            }
                          </span>
                          <span>
                            {pages[2]}{" "}
                            {
                              db.items.filter(
                                (i) =>
                                  i.project === v.id &&
                                  i.kind === "C" &&
                                  !retired.has(i.id),
                              ).length
                            }
                          </span>
                        </div>
                      </article>
                    ))}
                  {(page === 1 || page === 2) &&
                    rows.map((i) => (
                      <article key={i.id}>
                        <div className="row">
                          <b>
                            {label(i)} · {i.data.title}
                          </b>
                          <span className="badge">
                            {superseded.has(i.id)
                              ? t("이전 버전", "Previous")
                              : i.kind === "R"
                                ? categories[
                                    i.data.category as keyof typeof categories
                                  ]
                                : i.data.priority +
                                  " · " +
                                  (ready(i)
                                    ? approve
                                    : superseded.has(i.req)
                                      ? t("연결 갱신 필요", "Relink required")
                                      : t("초안", "Draft"))}
                          </span>
                        </div>
                        <details>
                          <summary>
                            {t("상세 보기", "Details")} · {i.created} UTC{" "}
                            {i.previous && " ← " + label(find(i.previous))}
                          </summary>
                          {details(i)}
                        </details>
                        {!p?.archived && !superseded.has(i.id) && (
                          <footer>
                            {i.kind === "R" && (
                              <Suggestions
                                item={i}
                                en={en}
                                done={async () => {
                                  await refresh();
                                  go(2);
                                }}
                              />
                            )}
                            {i.kind === "R" && (
                              <button
                                className="primary"
                                onClick={() =>
                                  open({ type: "generate", item: i })
                                }
                              >
                                {t("경계값 생성", "Generate cases")}
                              </button>
                            )}
                            <button
                              onClick={() => open({ type: i.kind, item: i })}
                            >
                              <Pencil />
                              {edit}
                            </button>
                            {i.kind === "C" && ready(i) && (
                              <Automatic
                                item={i}
                                target={p!.target}
                                t={t}
                                done={async () => {
                                  await refresh();
                                  go(3);
                                }}
                              />
                            )}
                            {i.kind === "C" && !superseded.has(i.req) && (
                              <button
                                className="primary"
                                onClick={() =>
                                  open({
                                    type: ready(i) ? "run" : "review",
                                    item: i,
                                  })
                                }
                              >
                                {ready(i)
                                  ? actions[3]
                                  : t("검토 및 승인", "Review & approve")}
                              </button>
                            )}
                          </footer>
                        )}
                      </article>
                    ))}
                  {page === 3 &&
                    records.map((r) => (
                      <article key={r.id}>
                        <div className="row">
                          <b>
                            {label(find(r.item))} · {find(r.item).data.title}
                          </b>
                          <span className="badge" data-status={r.status}>
                            {r.status}
                          </span>
                        </div>
                        <p>
                          #{r.id} ·{" "}
                          {r.plan
                            ? t("계획", "Plan") + " #" + r.plan
                            : t("계획 외", "Unplanned")}{" "}
                          · {r.actual}
                        </p>
                        {r.mode && (
                          <div className="row">
                            <span>
                              {r.mode.toUpperCase()}{" "}
                              {r.mode.endsWith("-mock") &&
                                t("모의 시험", "Mock")}{" "}
                              · {r.duration_ms} ms
                            </span>
                            {!!r.evidence && (
                              <a
                                href={"/api/evidence/" + r.id}
                                target="_blank"
                                rel="noopener noreferrer"
                              >
                                {t("화면 증적", "Screenshot")}
                              </a>
                            )}
                          </div>
                        )}
                        {r.defect && (
                          <p>
                            {t("재시험", "Retest")} D-{r.defect}
                          </p>
                        )}
                        {r.status === "FAIL" &&
                          !r.mode?.endsWith("-mock") &&
                          !db.defects.some((d) => d.failure === r.id) &&
                          !p?.archived && (
                            <button
                              onClick={() =>
                                open({ type: "report", failure: r })
                              }
                            >
                              {t("결함 등록", "Report defect")}
                            </button>
                          )}
                        {db.defects
                          .filter((d) => d.failure === r.id)
                          .map((d) => {
                            const attempts = runs.filter(
                              (v) => v.defect === d.id,
                            );
                            return (
                              <div className="details" key={d.id}>
                                <b>
                                  D-{d.id} · {d.severity} ·{" "}
                                  {d.closed ? "CLOSED" : "OPEN"}
                                </b>
                                <p>{d.reproduction}</p>
                                <p>{d.evidence}</p>
                                {attempts.map((a) => (
                                  <p key={a.id}>
                                    #{a.id} · {a.status} · {a.actual}
                                  </p>
                                ))}
                                {!d.closed && !p?.archived && (
                                  <footer>
                                    {ready(find(r.item)) ? (
                                      <button
                                        onClick={() =>
                                          open({
                                            type: "run",
                                            item: find(r.item),
                                            defect: d.id,
                                          })
                                        }
                                      >
                                        {t("재시험", "Retest")}
                                      </button>
                                    ) : (
                                      <span>
                                        {t(
                                          "이전 버전 · 재시험 불가",
                                          "Superseded · retest unavailable",
                                        )}
                                      </span>
                                    )}
                                    {attempts[0]?.status === "PASS" && (
                                      <button
                                        disabled={busy}
                                        onClick={() =>
                                          write(p!.id + "/close/" + d.id, {})
                                        }
                                      >
                                        {t("결함 종료", "Close defect")}
                                      </button>
                                    )}
                                  </footer>
                                )}
                              </div>
                            );
                          })}

                        <details>
                          <summary>
                            {r.created} UTC · {r.environment}
                          </summary>
                          {(r.mode === "web" || r.mode === "api") && (
                            <p>
                              {t(
                                "예약 조회 응답 헤더",
                                "Reservation response headers",
                              )}{" "}
                              · <Headers run={r} t={t} />
                            </p>
                          )}
                          {details(find(r.item))}
                        </details>
                      </article>
                    ))}
                  {page === 0 && !past && !query && practice}
                </>
              )}
            </>
          )}
        </section>
      </main>
      <dialog
        ref={dialog}
        onCancel={(ev) => (busy ? ev.preventDefault() : setEditor(undefined))}
      >
        {e && (
          <form
            key={e.type}
            onSubmit={(ev) => {
              ev.preventDefault();
              submit(ev.currentTarget);
            }}
          >
            <div className="row">
              <h2>
                {e.type === "generate"
                  ? t("정수 경계값 생성", "Integer boundaries")
                  : e.type === "report"
                    ? t("결함 등록", "Report defect")
                    : e.defect
                      ? t("재시험", "Retest") + " D-" + e.defect
                      : e.type === "review"
                        ? approve
                        : e.type === "run"
                          ? actions[3]
                          : item || project
                            ? edit
                            : actions[["P", "R", "C"].indexOf(e.type)]}
              </h2>
              <button
                type="button"
                disabled={busy}
                aria-label={t("닫기", "Close")}
                onClick={() => setEditor(undefined)}
              >
                <X />
              </button>
            </div>
            {e.type === "generate" ? (
              <>
                <b>{item?.data.title}</b>
                <p>{item?.data.acceptance}</p>
                <label>
                  {t("최솟값", "Minimum")}
                  <input type="number" step="1" required name="low" />
                </label>
                <label>
                  {t("최댓값", "Maximum")}
                  <input type="number" step="1" required name="high" />
                </label>
                <p>
                  {t(
                    "양 끝을 포함하는 범위입니다. 경계 안팎의 정수와 허용·거절 기대값을 초안으로 저장합니다.",
                    "Inclusive range. Save drafts with boundary inputs and predicted acceptance.",
                  )}
                </p>
              </>
            ) : e.type === "report" ? (
              <>
                <p>{e.failure?.actual}</p>
                <label>
                  {t("심각도", "Severity")}
                  <select name="severity" defaultValue="S2">
                    {["S1", "S2", "S3", "S4"].map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </label>
                <label>
                  {t("재현 절차", "Reproduction")}
                  <textarea
                    required
                    name="reproduction"
                    defaultValue={find(e.failure!.item).data.steps}
                  />
                </label>
                <label>
                  {t("증적 참조", "Evidence reference")}
                  <input name="evidence" />
                </label>
              </>
            ) : e.type === "P" ? (
              <>
                <label>
                  {t("프로젝트 이름", "Project name")}
                  <input
                    required
                    maxLength={120}
                    name="name"
                    defaultValue={project?.name}
                  />
                </label>
                <label>
                  {t("시험 대상 (선택)", "Target (optional)")}
                  <input name="target" defaultValue={project?.target} />
                  <span>
                    {t(
                      "내장 예약 자동 시험 대상",
                      "Built-in automation target",
                    )}{" "}
                    · demo://reservation
                    <br />
                    Appium · appium://android/reservation ·
                    appium://ios/reservation
                  </span>
                </label>
              </>
            ) : e.type === "run" || e.type === "review" ? (
              <>
                {item ? (
                  <b>
                    {item.data.title} · {item.data.priority}
                  </b>
                ) : (
                  <select
                    aria-label={pages[2]}
                    value={chosen}
                    onChange={(ev) => setRunId(+ev.target.value)}
                  >
                    {approved.map((i) => (
                      <option key={i.id} value={i.id}>
                        {label(i)} · {i.data.title}
                      </option>
                    ))}
                  </select>
                )}
                {chosen && details(find(chosen))}
                {e.type === "run" && (
                  <>
                    <label>
                      {t("판정", "Status")}
                      <select name="status" required defaultValue="">
                        <option value="" disabled>
                          —
                        </option>
                        {["PASS", "FAIL", "BLOCKED", "SKIPPED", "ERROR"].map(
                          (s) => (
                            <option key={s}>{s}</option>
                          ),
                        )}
                      </select>
                    </label>
                    <label>
                      {t("실제결과", "Actual result")}
                      <textarea name="actual" required />
                    </label>
                    <label>
                      {t("시험 환경", "Environment")}
                      <input name="environment" />
                    </label>
                  </>
                )}
              </>
            ) : (
              <>
                <label>
                  {t("제목", "Title")}
                  <input
                    required
                    name="title"
                    defaultValue={item?.data.title}
                  />
                </label>
                {e.type === "R" ? (
                  <label>
                    {t("분류", "Category")}
                    <select name="category" defaultValue={item?.data.category}>
                      {Object.entries(categories).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  <>
                    <label>
                      {pages[1]}
                      <select
                        required
                        name="req"
                        defaultValue={
                          item?.req && !superseded.has(item.req) ? item.req : ""
                        }
                      >
                        <option value="" disabled>
                          —
                        </option>
                        {reqs.map((i) => (
                          <option key={i.id} value={i.id}>
                            {label(i)} · {i.data.title}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      {t("우선순위", "Priority")}
                      <select
                        name="priority"
                        defaultValue={item?.data.priority ?? "P2"}
                      >
                        <option>P1</option>
                        <option>P2</option>
                        <option>P3</option>
                      </select>
                    </label>
                  </>
                )}
                {Object.entries(fields)
                  .filter(([k]) => (e.type === "R") === (k === "acceptance"))
                  .map(([k, v]) => (
                    <label key={k}>
                      {v}
                      <textarea
                        name={k}
                        defaultValue={item?.data[k]}
                        required={!["conditions", "inputs"].includes(k)}
                      />
                    </label>
                  ))}
                {item && (
                  <p>
                    {t(
                      "새 버전으로 저장되며 관련 케이스는 재승인이 필요합니다.",
                      "Creates a revision. Related cases need fresh approval.",
                    )}
                  </p>
                )}
              </>
            )}
            {error && <p role="alert">{error}</p>}
            <button disabled={busy} className="primary">
              {e.type === "review" ? approve : save}
            </button>
          </form>
        )}
      </dialog>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
