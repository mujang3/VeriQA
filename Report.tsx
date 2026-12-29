import { useRef } from "react";
import { FileDown, X } from "lucide-react";
import type { Item, Run, State } from "./main";

type Translate = (ko: string, en: string) => string;
type Metric = { numerator: number; denominator: number };
type Props = {
  plan: number;
  project: number;
  prior?: number;
  reqs: Item[];
  cases: Item[];
  latest: string[];
  results: Run[];
  defects: State["defects"];
  regressions: Set<number>;
  t: Translate;
  metrics: { coverage: Metric; execution: Metric; pass: Metric };
  counts: Record<string, number>;
};

export function ratio({ numerator, denominator }: Metric) {
  return denominator
    ? numerator +
        "/" +
        denominator +
        " · " +
        Number(((100 * numerator) / denominator).toFixed(1)) +
        "%"
    : "—";
}

export function Headers({ run, t }: { run: Run; t: Translate }) {
  if (!run.presence) return <span>{t("미관측", "Not observed")}</span>;
  return (
    <span>
      {Object.entries(run.presence)
        .map(
          ([name, present]) =>
            name +
            " · " +
            (present
              ? t("있음", "Present")
              : t("없음 (검토)", "Absent (review)")),
        )
        .join(" / ")}
    </span>
  );
}

function snapshot({
  plan,
  project,
  prior,
  reqs,
  cases,
  latest,
  results,
  defects,
  regressions,
  metrics,
  counts,
}: Props) {
  const open = defects.filter((d) => !d.closed);
  return {
    version: 1,
    project,
    plan,
    previousPlan: prior ?? null,
    metrics,
    counts,
    openDefects: open.length,
    severity: Object.fromEntries(
      ["S1", "S2", "S3", "S4"].map((s) => [
        s,
        open.filter((d) => d.severity === s).length,
      ]),
    ),
    regressions: [...regressions],
    requirements: reqs.map((q) => q.id),
    cases: cases.map((c, index) => ({
      id: c.id,
      requirement: c.req,
      status: latest[index],
    })),
    history: results.map((r) => ({
      id: r.id,
      item: r.item,
      status: r.status,
      mode: r.mode ?? "manual",
      durationMs: r.duration_ms,
      createdUTC: r.created,
      retestOf: r.defect,
      headers: r.presence,
    })),
    defects: defects.map((d) => ({
      id: d.id,
      failure: d.failure,
      severity: d.severity,
      closed: !!d.closed,
    })),
  };
}

const sheet = `
body{max-width:1024px;margin:36px auto;padding:0 24px;font:15px/1.6 system-ui;color:#192238}
h2{color:#5144cf}h3{margin-top:2em}table{width:100%;border-collapse:collapse}
td,th{text-align:left;border-bottom:1px solid #ddd;padding:8px;overflow-wrap:anywhere}
th{background:#efeeff}tr{break-inside:avoid}p{color:#47516a}
@media print{body{font-size:11px;margin:0;padding:0}h3{break-after:avoid}}
`;

export function Report(props: Props) {
  const { t, plan, results } = props;
  const data = snapshot(props);
  const ref = useRef<HTMLDialogElement>(null);
  const content = useRef<HTMLDivElement>(null);
  function download(format: "html" | "json") {
    const html = format === "html";
    const body = html
      ? '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src &apos;none&apos;; style-src &apos;unsafe-inline&apos;"><title>VeriQA #' +
        plan +
        "</title><style>" +
        sheet +
        "</style>" +
        content.current!.outerHTML
      : JSON.stringify(data, null, 2);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([body], { type: html ? "text/html" : "application/json" }),
    );
    link.download = "VeriQA-" + props.project + "-" + plan + "." + format;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  }
  return (
    <>
      <button className="outline" onClick={() => ref.current?.showModal()}>
        <FileDown />
        {t("시험 보고서", "Test report")}
      </button>
      <dialog ref={ref} className="report">
        <div className="row">
          <button className="primary" onClick={() => download("html")}>
            {t("HTML 저장", "Save HTML")}
          </button>
          <button className="outline" onClick={() => download("json")}>
            {t("JSON 저장", "Save JSON")}
          </button>
          <button
            onClick={() => ref.current?.close()}
            aria-label={t("닫기", "Close")}
          >
            <X />
          </button>
        </div>
        <div ref={content}>
          <h2>VeriQA · {t("시험 보고서", "Test report")}</h2>
          <p>
            {t("프로젝트", "Project")} #{data.project} · {t("계획", "Plan")} #
            {plan} ·{" "}
            {t("자유 입력과 증적 원본 제외", "Free text and evidence excluded")}
          </p>
          <h3>{t("최신 판정 집계", "Latest outcomes")}</h3>
          <p>
            {t("커버리지", "Coverage")} {ratio(data.metrics.coverage)} ·{" "}
            {t("실행률", "Execution")} {ratio(data.metrics.execution)} ·{" "}
            {t("성공률", "Pass rate")} {ratio(data.metrics.pass)}
          </p>
          <p>
            {Object.entries(data.counts)
              .map(([s, n]) => s + " " + n)
              .join(" · ")}
          </p>
          <p>
            {t(
              "승인 사례가 연결된 요구사항을 커버리지에 포함합니다. 실행률은 PASS·FAIL·ERROR, 성공률은 PASS와 FAIL만 집계합니다. 분모가 0이면 —로 표시합니다. 성공률은 전체 품질 점수가 아닙니다.",
              "Coverage counts requirements linked to approved cases. Execution counts PASS, FAIL and ERROR. Pass rate uses only PASS and FAIL. A dash means no denominator. Pass rate is not a quality score.",
            )}
          </p>
          {data.previousPlan && (
            <p>
              #{data.previousPlan} → #{plan} · PASS → FAIL ·{" "}
              {data.regressions.length}{" "}
              {data.regressions.map((id) => "C-" + id).join(", ")}
            </p>
          )}
          <h3>{t("요구사항별 사례", "Cases by requirement")}</h3>
          {data.requirements.map((id) => (
            <p key={id}>
              R-{id} ·{" "}
              {data.cases
                .filter((c) => c.requirement === id)
                .map((c) => "C-" + c.id + " " + c.status)
                .join(" / ") || t("미연결", "Unlinked")}
            </p>
          ))}
          <h3>{t("실행 이력 · 최신순", "History · newest first")}</h3>
          <table>
            <thead>
              <tr>
                <th>ID · UTC</th>
                <th>{t("사례", "Case")}</th>
                <th>{t("판정", "Status")}</th>
                <th>{t("실행 방식", "Mode")}</th>
                <th>ms</th>
              </tr>
            </thead>
            <tbody>
              {data.history.map((r) => (
                <tr key={r.id}>
                  <td>
                    #{r.id} · {r.createdUTC}
                  </td>
                  <td>C-{r.item}</td>
                  <td>
                    {r.status}
                    {r.retestOf && " · D-" + r.retestOf}
                  </td>
                  <td>{r.mode}</td>
                  <td>{r.durationMs ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3>
            {t("미해결 결함", "Open defects")} · {data.openDefects}
          </h3>
          <p>
            {Object.entries(data.severity)
              .map(([s, n]) => s + " " + n)
              .join(" · ")}
          </p>
          {data.defects.map((d) => (
            <p key={d.id}>
              D-{d.id} · #{d.failure} · {d.severity} ·{" "}
              {d.closed ? "CLOSED" : "OPEN"}
            </p>
          ))}
          <h3>{t("예약 조회 응답 헤더", "Reservation response headers")}</h3>
          <p>
            {t(
              "존재 여부만 관측합니다. 누락 항목은 적용 여부를 검토하세요. 값의 적합성은 판정하지 않습니다.",
              "Presence only. Review applicability of missing headers. Values are not evaluated.",
            )}
          </p>
          {results.some((r) => r.mode === "api" || r.mode === "web") ? (
            results
              .filter((r) => r.mode === "api" || r.mode === "web")
              .map((r) => (
                <p key={r.id}>
                  #{r.id} · <Headers run={r} t={t} />
                </p>
              ))
          ) : (
            <p>{t("자동 시험 없음", "No automated runs")}</p>
          )}
        </div>
      </dialog>
    </>
  );
}
