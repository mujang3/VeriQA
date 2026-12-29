import { useEffect, useRef, useState } from "react";
import { Play, X } from "lucide-react";
import type { Item } from "./main";

type Props = {
  item: Item;
  target: string;
  t: (ko: string, en: string) => string;
  done: () => Promise<void>;
};

export function Automatic({ item, target, t, done }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (open) ref.current?.showModal();
  }, [open]);
  const [web, setWeb] = useState(false);
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [stopping, setStopping] = useState(false);
  const valid =
    target === "demo://reservation" &&
    /^(0|-?[1-9][0-9]{0,15})$/.test(item.data.inputs ?? "") &&
    ["Accept", "Reject", "허용", "거절"].includes(item.data.expected);
  const headers = { "Content-Type": "application/json", "X-VeriQA": "1" };
  async function start(form: HTMLFormElement) {
    const id = crypto.randomUUID();
    const data = new FormData(form);
    setToken(id);
    setStopping(false);
    setError("");
    try {
      const res = await fetch(
        "/api/" + item.project + "/automatic/" + item.id,
        {
          method: "POST",
          headers,
          body: JSON.stringify({
            token: id,
            target,
            mode: web ? "web" : "api",
            expires: Math.floor(Date.now() / 1000) + 60,
            consent: data.has("consent"),
            capture: web && data.has("capture"),
          }),
        },
      );
      if (!res.ok) {
        setError(
          t(
            "실행 거부 · 대상, 승인 버전과 동시 실행 여부를 확인하세요.",
            "Denied. Check target, approval and active runs.",
          ),
        );
        return;
      }
      ref.current?.close();
      await done();
    } catch {
      setError(
        t("연결 오류 · 기록을 확인하세요.", "Connection error. Check records."),
      );
    } finally {
      setToken("");
      form.reset();
      setWeb(false);
    }
  }
  async function stop() {
    setStopping(true);
    try {
      const res = await fetch("/api/" + item.project + "/stop/" + token, {
        method: "POST",
        headers,
      });
      if (!res.ok) throw Error();
    } catch {
      setStopping(false);
      setError(t("중지할 실행을 찾지 못했습니다.", "No active run found."));
    }
  }
  return (
    <>
      <button
        onClick={() => {
          setError("");
          setOpen(true);
        }}
      >
        <Play />
        {t("자동 시험", "Automate")}
      </button>
      {open && (
        <dialog
          onClose={() => {
            setOpen(false);
            setWeb(false);
          }}
          ref={ref}
          onCancel={(ev) => {
            if (token) ev.preventDefault();
          }}
        >
          <form
            onSubmit={(ev) => {
              ev.preventDefault();
              if (!token) start(ev.currentTarget);
            }}
          >
            <div className="row">
              <h2>{t("예약 가능 여부 조회", "Reservation lookup")}</h2>
              <button
                type="button"
                disabled={!!token}
                aria-label={t("닫기", "Close")}
                onClick={() => ref.current?.close()}
              >
                <X />
              </button>
            </div>
            <b>{item.data.title}</b>
            <p>
              {t(
                "내장 예약 서비스 · 1~6명 허용 · 외부 전송 없음",
                "Built-in fixture · 1–6 guests · No external requests",
              )}
            </p>
            {!valid ? (
              <p role="alert">
                {t(
                  "프로젝트 대상은 demo://reservation, 입력 데이터는 정수, 기대결과는 허용 또는 거절이어야 합니다.",
                  "Use demo://reservation as the project target, an integer input and Accept or Reject.",
                )}
              </p>
            ) : (
              <>
                <div className="details">
                  {target} · {item.data.inputs} → {item.data.expected}
                </div>
                <label>
                  {t("실행 방식", "Runner")}
                  <select
                    name="mode"
                    disabled={!!token}
                    value={web ? "web" : "api"}
                    onChange={(ev) => setWeb(ev.target.value === "web")}
                  >
                    <option value="api">API · HTTPX</option>
                    <option value="web">Web · Playwright</option>
                  </select>
                </label>
                <p>
                  {web ? "GET / → " : ""}GET /availability?guests=
                  {item.data.inputs} · {t("제한 시간 30초", "30s timeout")}
                </p>
                {web && (
                  <label className="check">
                    <input disabled={!!token} type="checkbox" name="capture" />
                    {t(
                      "입력값을 가린 화면 저장 (7일)",
                      "Save masked screenshot (7 days)",
                    )}
                  </label>
                )}
                <label className="check">
                  <input
                    disabled={!!token}
                    required
                    type="checkbox"
                    name="consent"
                  />
                  {t(
                    "표시된 범위에 한해 이번 실행을 승인합니다.",
                    "Authorize this run within the displayed scope.",
                  )}
                </label>
                {token ? (
                  <button type="button" disabled={stopping} onClick={stop}>
                    {stopping
                      ? t("중지 중", "Stopping")
                      : t("시험 중지", "Stop run")}
                  </button>
                ) : (
                  <button className="primary">
                    {t("실행 시작", "Start run")}
                  </button>
                )}
              </>
            )}
            {error && <p role="alert">{error}</p>}
          </form>
        </dialog>
      )}
    </>
  );
}
