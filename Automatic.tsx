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
  const live =
    target === "appium://android/reservation"
      ? "android-appium"
      : target === "appium://ios/reservation"
        ? "ios-appium"
        : "";
  const [selected, setSelected] = useState("api");
  const mode = live || selected;
  const web = mode === "web";
  const mock = mode.endsWith("-mock");
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [stopping, setStopping] = useState(false);
  const valid =
    (!!live || target === "demo://reservation") &&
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
            mode,
            expires: Math.floor(Date.now() / 1000) + (live ? 210 : 60),
            consent: data.has("consent"),
            capture: web && data.has("capture"),
          }),
        },
      );
      if (!res.ok) {
        setError(
          t(
            "실행 거부 · 대상, 기기 설정, 승인 버전과 동시 실행 여부를 확인하세요.",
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
      setSelected("api");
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
            setSelected("api");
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
              {live
                ? t(
                    "전용 시험 기기에서 브라우저를 엽니다. Appium이 보조 앱을 설치하거나 브라우저 상태를 변경할 수 있습니다.",
                    "Opens a browser on the configured test device. Appium may install helper apps or change browser state.",
                  )
                : t(
                    "내장 예약 서비스 · 1~6명 허용 · 외부 전송 없음",
                    "Built-in fixture · 1–6 guests · No external requests",
                  )}
            </p>
            {!valid ? (
              <p role="alert">
                {t(
                  "지원되는 예약 시험 대상을 등록하고 입력 데이터는 정수, 기대결과는 허용 또는 거절이어야 합니다.",
                  "Use a supported reservation target, an integer input and Accept or Reject.",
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
                    value={mode}
                    onChange={(ev) => setSelected(ev.target.value)}
                  >
                    {live ? (
                      <option value={live}>
                        {live === "android-appium"
                          ? "Android · Chrome"
                          : "iOS · Safari"}{" "}
                        · Appium
                      </option>
                    ) : (
                      <>
                        <option value="api">API · HTTPX</option>
                        <option value="web">Web · Playwright</option>
                        <option value="android-mock">
                          Android · {t("모의 시험", "Mock")}
                        </option>
                        <option value="ios-mock">
                          iOS · {t("모의 시험", "Mock")}
                        </option>
                      </>
                    )}
                  </select>
                </label>
                <p>
                  {live
                    ? t(
                        "127.0.0.1:4723 · 서버에 지정한 기기에서 내장 페이지 열기 → 인원 입력 → 조회 → 세션 종료",
                        "127.0.0.1:4723 · Configured device · Open bundled page → Enter guests → Check → End session",
                      )
                    : mock
                      ? t(
                          "기기 연결 없음 · 계획 통계 제외",
                          "No device connection · Excluded from plan metrics",
                        )
                      : (web ? "GET / → " : "") +
                        "GET /availability?guests=" +
                        item.data.inputs}{" "}
                  ·{" "}
                  {live
                    ? t("제한 시간 180초", "180s timeout")
                    : t("제한 시간 30초", "30s timeout")}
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
                    key={mode}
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
