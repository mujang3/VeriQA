import { Report, ratio } from "./Report";
import { useState } from "react";
import type { State, Item, Run } from "./main";

type Props = {
  db: State;
  pid: number;
  items: Item[];
  runs: Run[];
  t: (ko: string, en: string) => string;
  freeze: () => void;
  disabled: boolean;
};
export function Trace({ db, pid, items, runs, t, freeze, disabled }: Props) {
  const plans = db.plans.filter((p) => p.project === pid);
  const [selected, select] = useState(0);
  const active = selected || plans[0]?.id;
  const ids = new Set(
    db.scope.filter((s) => s.plan === active).map((s) => s.item),
  );
  const scope = items.filter((i) => ids.has(i.id));
  const reqs = scope.filter((i) => i.kind === "R");
  const cases = scope.filter((i) => i.kind === "C");
  const linked = new Set(cases.map((i) => i.req));
  const results = runs.filter((r) => r.plan === active);
  const latest = cases.map(
    (c) => results.find((r) => r.item === c.id)?.status ?? "TODO",
  );
  const previous = plans[plans.findIndex((p) => p.id === active) + 1];
  const regressions = new Set(
    cases
      .filter(
        (c, index) =>
          previous &&
          latest[index] === "FAIL" &&
          runs.find((r) => r.plan === previous.id && r.item === c.id)
            ?.status === "PASS",
      )
      .map((c) => c.id),
  );
  const count = (status: string) => latest.filter((s) => s === status).length;
  const counts = Object.fromEntries(
    ["PASS", "FAIL", "ERROR", "BLOCKED", "SKIPPED", "TODO"].map((s) => [
      s,
      count(s),
    ]),
  );
  const decided = count("PASS") + count("FAIL");
  const metrics = {
    coverage: { numerator: linked.size, denominator: reqs.length },
    execution: {
      numerator: decided + count("ERROR"),
      denominator: cases.length,
    },
    pass: { numerator: count("PASS"), denominator: decided },
  };
  const defects = db.defects.filter((d) =>
    results.some((r) => r.id === d.failure),
  );
  const open = defects.filter((d) => !d.closed);
  return (
    <>
      <div className="heading">
        <h1>{t("요구사항 추적표", "Traceability")}</h1>
        <button
          className="primary"
          disabled={disabled}
          onClick={() => {
            select(0);
            freeze();
          }}
        >
          {t("계획 확정", "Freeze plan")}
        </button>
      </div>
      <p>
        {t(
          "현재 요구사항과 승인 사례를 고정합니다. 이후 일반 결과는 최신 계획의 해당 사례에만 집계됩니다.",
          "Freeze current requirements and approved cases. New regular results count only for cases in the latest plan.",
        )}
      </p>
      {active ? (
        <>
          <div className="toolbar">
            <select
              aria-label={t("계획", "Plan")}
              value={active}
              onChange={(ev) => select(+ev.target.value)}
            >
              {plans.map((p) => (
                <option key={p.id} value={p.id}>
                  #{p.id} · {p.created} UTC
                </option>
              ))}
            </select>
            <Report
              key={active}
              {...{
                project: pid,
                plan: active,
                prior: previous?.id,
                reqs,
                cases,
                latest,
                results,
                defects,
                regressions,
                t,
                metrics,
                counts,
              }}
            />
          </div>
          <div className="stats">
            {[
              [t("요구사항 커버리지", "Coverage"), ratio(metrics.coverage)],
              [t("실행률", "Execution"), ratio(metrics.execution)],
              [t("성공률", "Pass rate"), ratio(metrics.pass)],
              [t("미해결 결함", "Open defects"), open.length],
            ].map(([name, value]) => (
              <article key={name}>
                <small>{name}</small>
                <b>{value}</b>
              </article>
            ))}
          </div>
          <article>
            <div className="row">
              {Object.keys(counts).map((s) => (
                <span className="badge" key={s}>
                  {s} {counts[s]}
                </span>
              ))}
            </div>
            {previous && (
              <p>
                {t("직전 계획 대비 회귀", "Regressions vs previous plan")} ·
                PASS → FAIL · {regressions.size}
              </p>
            )}
            <p>
              {t(
                "사례별 최신 결과 기준입니다. 실행은 PASS·FAIL·ERROR, 성공률은 PASS와 FAIL만 포함합니다. TODO는 미실행입니다.",
                "Latest per case. Execution counts PASS, FAIL and ERROR. Pass rate excludes all except PASS and FAIL. TODO means not run.",
              )}
            </p>
            <p>
              {t("미해결", "Open")} ·{" "}
              {["S1", "S2", "S3", "S4"]
                .map(
                  (s) => s + " " + open.filter((d) => d.severity === s).length,
                )
                .join(" · ")}
            </p>
          </article>
          {reqs.map((q) => (
            <article key={q.id}>
              <b>
                R-{String(q.id).padStart(3, "0")} · {q.data.title}
              </b>
              <p>{q.data.acceptance}</p>
              {!linked.has(q.id) && (
                <p>{t("연결된 승인 사례 없음", "No approved cases")}</p>
              )}
              {cases
                .filter((c) => c.req === q.id)
                .map((c) => {
                  const history = results.filter((r) => r.item === c.id);
                  return (
                    <details key={c.id}>
                      <summary>
                        C-{String(c.id).padStart(3, "0")} · {c.data.title} ·{" "}
                        {history[0]?.status ?? "TODO"}{" "}
                        {regressions.has(c.id) && " · PASS → FAIL"}
                      </summary>
                      <p>
                        {c.data.steps} → {c.data.expected}
                      </p>
                      {history.map((r) => {
                        const issue = defects.find((d) => d.failure === r.id);
                        return (
                          <div className="details" key={r.id}>
                            #{r.id} · {r.status} · {r.environment} · {r.created}{" "}
                            UTC
                            <p>{r.actual}</p>
                            {r.defect && (
                              <b>
                                {t("재시험", "Retest")} D-{r.defect}
                              </b>
                            )}
                            {issue && (
                              <p>
                                D-{issue.id} · {issue.severity} ·{" "}
                                {issue.closed ? "CLOSED" : "OPEN"} ·{" "}
                                {issue.reproduction} · {issue.evidence}
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </details>
                  );
                })}
            </article>
          ))}
        </>
      ) : (
        <article className="empty">
          {t(
            "케이스를 승인한 후 첫 계획을 확정하세요.",
            "Approve a case to freeze your first plan.",
          )}
        </article>
      )}
    </>
  );
}
