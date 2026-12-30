import { useState, useEffect, useRef } from "react";
import { Sparkles, X } from "lucide-react";
import type { Item } from "./main";

type Preview = {
  token: string;
  provider: string;
  destination: string;
  body: { model: string; messages: { content: string }[] };
};
type Props = { item: Item; en: boolean; done: () => Promise<void> };
export function Suggestions({ item, en, done }: Props) {
  const t = (ko: string, eng: string) => (en ? eng : ko);
  const [open, setOpen] = useState(false);
  const [provider, setProvider] = useState("demo");
  const [preview, setPreview] = useState<Preview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open) dialog.current?.showModal();
  }, [open]);
  function reset() {
    setPreview(undefined);
    setError("");
  }
  async function submit() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const path = preview ? "propose" : "preview";
      const response = await fetch(
        "/api/" + item.project + "/" + path + "/" + item.id,
        {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-VeriQA": "1" },
          body: JSON.stringify(
            preview
              ? { token: preview.token, consent: true }
              : { provider, lang: en ? "en" : "ko" },
          ),
        },
      );
      if (!response.ok) {
        setError(
          response.status === 409
            ? t(
                "공급자 설정과 요구사항 버전을 확인하세요.",
                "Check provider configuration and requirement version.",
              )
            : response.status === 502
              ? t(
                  "공급자 연결 또는 응답 검증에 실패했습니다. 저장된 초안이 없습니다.",
                  "Provider unavailable or invalid response. No drafts saved.",
                )
              : t(
                  "동의가 만료되었거나 요청이 거부되었습니다.",
                  "Expired or rejected request.",
                ),
        );
        setPreview(undefined);
        return;
      }
      if (preview) {
        await done();
      } else setPreview(await response.json());
    } catch {
      setError(
        t(
          "연결 오류입니다. 초안 목록을 확인하세요.",
          "Connection error. Check your drafts.",
        ),
      );
      setPreview(undefined);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <button
        onClick={() => {
          reset();
          setProvider("demo");
          setOpen(true);
        }}
      >
        <Sparkles />
        {t("AI 제안", "AI suggestions")}
      </button>
      {open && (
        <dialog
          className="suggestions"
          ref={dialog}
          onClose={() => setOpen(false)}
          onCancel={(ev) => {
            if (busy) ev.preventDefault();
          }}
        >
          <form
            onSubmit={(ev) => {
              ev.preventDefault();
              submit();
            }}
          >
            <div className="row">
              <h2>{t("테스트케이스 제안", "Suggest test cases")}</h2>
              <button
                type="button"
                disabled={busy}
                onClick={() => dialog.current?.close()}
                aria-label={t("닫기", "Close")}
              >
                <X />
              </button>
            </div>
            <label>
              {t("공급자", "Provider")}
              <select
                name="provider"
                disabled={busy}
                value={provider}
                onChange={(ev) => {
                  reset();
                  setProvider(ev.target.value);
                }}
              >
                <option value="demo">
                  {t("모의 응답 · AI 호출 없음", "Demo · no AI call")}
                </option>
                <option value="ollama">Ollama · 127.0.0.1</option>
                <option value="openai">OpenAI · api.openai.com</option>
              </select>
            </label>
            <p>
              {provider === "openai"
                ? t(
                    "외부로 전송되며 API 요금이 발생할 수 있습니다.",
                    "External request. API charges may apply.",
                  )
                : provider === "ollama"
                  ? t(
                      "로컬 Ollama의 모델과 네트워크 설정을 확인하세요.",
                      "Verify local Ollama model and network settings.",
                    )
                  : t(
                      "고정 예시로 검토 절차를 체험합니다.",
                      "Try the review flow with a fixed example.",
                    )}
            </p>
            {provider === "ollama" && !preview && (
              <details>
                <summary>{t("로컬 모델 설정 방법", "Set up a local model")}</summary>
                <p>{t("ollama list로 설치한 모델명을 확인하세요. 서버 환경 변수 VERIQA_OLLAMA_MODEL에 해당 이름을 지정한 뒤 VeriQA를 다시 시작하세요.", "Run ollama list, set VERIQA_OLLAMA_MODEL to an installed model name and restart VeriQA.")}</p>
              </details>
            )}
            {preview && (
              <>
                <div className="model-summary">
                  <span>{t("모델", "Model")}</span><strong>{preview.body.model}</strong>
                  <span>{t("목적지", "Destination")}</span><strong>{preview.destination}</strong>
                </div>
                <div className="details">
                  <b>{t("요구사항 데이터", "Requirement data")}</b>
                  <p>{preview.body.messages[1].content}</p>
                </div>
                <details>
                  <summary>{t("전체 요청 본문", "Full request body")}</summary>
                  <pre className="payload">
                    {JSON.stringify(preview.body, null, 2)}
                  </pre>
                </details>
                <p>
                  {t(
                    "자동 가림에는 한계가 있습니다. 민감정보가 남아 있으면 닫고 요구사항을 수정하세요. 결과는 미승인 초안으로만 저장됩니다.",
                    "Redaction is partial. Close and edit the requirement if sensitive data remains. Results are unapproved drafts.",
                  )}
                </p>
                <div className="row">
                  <small>{t("미리보기 유효 시간 3분", "Preview valid for 3 minutes")}</small>
                  <button type="button" disabled={busy} onClick={reset}>
                    {t("다시 설정", "Edit settings")}
                  </button>
                </div>
                <label className="check">
                  <input type="checkbox" required disabled={busy} />
                  {t(
                    "표시된 본문과 목적지를 확인하고 한 번의 요청에 동의합니다.",
                    "I reviewed the payload and destination and approve one request.",
                  )}
                </label>
              </>
            )}
            {busy && preview && provider !== "demo" && (
              <p role="status">
                {provider === "ollama"
                  ? t("로컬 모델이 초안을 생성하고 있습니다. 최대 2분이 걸릴 수 있습니다.", "Generating local drafts. Allow up to 2 minutes.")
                  : t("외부 모델 응답을 기다리고 있습니다. 최대 45초가 걸릴 수 있습니다.", "Waiting for the external model. Allow up to 45 seconds.")}
              </p>
            )}
            {error && <p role="alert">{error}</p>}
            <button className="primary" disabled={busy}>
              {busy
                ? t("처리 중…", "Working…")
                : preview
                  ? t("초안 생성", "Generate drafts")
                  : t("요청 미리보기", "Preview request")}
            </button>
          </form>
        </dialog>
      )}
    </>
  );
}
