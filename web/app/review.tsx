import { useState, useEffect } from "react";
import {
  ArrowUpRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Maximize2,
  PencilLine,
  ScanText,
  ShieldCheck,
  TriangleAlert,
  X,
  History,
  ImageIcon,
} from "lucide-react";
import { Detail, money, title, api, date } from "./model";
import { EditForm, Modal } from "./forms";

function Preview({
  doc,
  index,
  expand,
}: {
  doc: Detail;
  index?: number;
  expand: () => void;
}) {
  const [url, setUrl] = useState(""),
    [error, setError] = useState(false);
  const [page, setPage] = useState(0);
  const line = index === undefined ? undefined : doc.lines[index];
  useEffect(() => {
    if (line) setPage(line.page);
  }, [line]);
  useEffect(() => {
    let active = true,
      link = "";
    setUrl("");
    setError(false);
    api("receipts/" + doc.id + "/pages/" + page, {}, true)
      .then((b) => {
        if (active) {
          link = URL.createObjectURL(b);
          setUrl(link);
        }
      })
      .catch(() => {
        if (active) setError(true);
      });
    return () => {
      active = false;
      if (link) URL.revokeObjectURL(link);
    };
  }, [doc.id, page]);
  return (
    <div className="preview">
      <button onClick={expand} aria-label="Ampliar comprovante">
        {url ? (
          <span>
            <img alt="Comprovante digitalizado" src={url} />
            {line?.top != null && page === line.page && (
              <i
                style={{
                  top: line.top * 100 + "%",
                  height: ((line.bottom || 0) - line.top) * 100 + "%",
                }}
              />
            )}
          </span>
        ) : error ? (
          "Falha na prévia"
        ) : (
          "Carregando…"
        )}
        <Maximize2 />
      </button>
      {doc.pages > 1 && (
        <div className="flex justify-center items-center">
          <button
            className="plain"
            aria-label="Página anterior"
            disabled={!page}
            onClick={() => setPage(page - 1)}
          >
            <ChevronLeft />
          </button>
          {page + 1}/{doc.pages}
          <button
            className="plain"
            aria-label="Próxima página"
            disabled={page === doc.pages - 1}
            onClick={() => setPage(page + 1)}
          >
            <ChevronRight />
          </button>
        </div>
      )}
    </div>
  );
}
export function Review({
  doc,
  open,
  save,
  decide,
  busy,
  close,
  error,
}: {
  doc: Detail;
  open: (id: number) => void;
  save: (data: Detail["data"]) => Promise<boolean>;
  decide: (ok: boolean, reason?: string) => Promise<boolean>;
  busy: boolean;
  close: () => void;
  error: string;
}) {
  const [mode, setMode] = useState(""),
    [focus, setFocus] = useState("total");
  const [reason, setReason] = useState("");
  const { data, check, fields, lines } = doc;
  const pending = doc.state === "pending";
  const changed =
    JSON.stringify(doc.original.items) !== JSON.stringify(data.items);
  const field = (key: string) => {
    const hover = () => setFocus(key);
    return { onFocus: hover, onMouseEnter: hover, onClick: hover };
  };
  const line = lines[fields[focus]];
  const img = (
    <Preview
      doc={doc}
      index={fields[focus]}
      expand={() => setMode(mode === "zoom" ? "" : "zoom")}
    />
  );
  return (
    <aside className="panel review">
      <div className="bar">
        <button
          className="plain mobileBack"
          onClick={close}
          aria-label="Voltar"
        >
          <ChevronLeft />
        </button>
        <h2>Detalhes da nota</h2>
        <small>#{String(doc.id).padStart(4, "0")}</small>
        <div className="ml-auto flex gap-2">
          {pending && (
            <button className="compact" onClick={() => setMode("edit")}>
              <PencilLine />
              Editar
            </button>
          )}
          <button
            className="plain"
            title="Histórico de decisões"
            aria-label="Histórico"
            onClick={() => setMode("log")}
          >
            <History />
          </button>
        </div>
      </div>
      <div className="document">
        {img}
        <div className="facts">
          <button {...field("vendor")}>
            <small>Fornecedor</small>
            <strong>{title(data.vendor) || "Sem fornecedor"}</strong>
          </button>
          <button {...field("cnpj")}>
            <small>CNPJ</small>
            {data.cnpj || "—"}
          </button>
          <button {...field("issued")}>
            <small>Emissão</small>
            {date(data.issued)}
          </button>
          <button {...field("total")}>
            <small>Total da nota</small>
            <b>{money(data.total)}</b>
          </button>
        </div>
      </div>
      <div className="reviewBody">
        <div className={"audit " + (check.issues.length ? "warn" : "")}>
          <div>
            {check.issues.length ? <TriangleAlert /> : <ShieldCheck />}
            <b>
              {check.issues.map((x) => x.label).join(" · ") ||
                "Dentro da política"}
            </b>
          </div>
          <p>
            {data.category} ·{" "}
            {check.limit ? "Limite de " + money(check.limit) : "Sem reembolso"}
          </p>
          {check.eligible != null &&
          data.total &&
          check.eligible < data.total ? (
            <div
              className="meter"
              aria-label={
                money(check.eligible) +
                " de " +
                money(data.total) +
                " elegíveis"
              }
              role="img"
            >
              <span
                style={{ width: (100 * check.eligible) / data.total + "%" }}
              />
            </div>
          ) : null}
          {check.duplicate && (
            <button
              className="compact mt-2"
              onClick={() => open(check.duplicate!)}
            >
              Abrir nota #{check.duplicate} <ArrowUpRight />
            </button>
          )}
          {check.issues.some((i) => i.code === "math") && (
            <p>
              Calculado em {money(check.computed)} com descontos e acréscimos.
            </p>
          )}
        </div>
        <div className="flex justify-between items-center mt-4 mb-1">
          <h3>Itens ({data.items.length})</h3>
          <button className="link" onClick={() => setMode("ocr")}>
            <ScanText />
            Ver leitura
          </button>
        </div>
        {data.items.map((i, j) => (
          <button
            className={"line " + (check.blocked.includes(j) ? "excluded" : "")}
            key={j}
            {...field(changed ? "" : "item" + j)}
          >
            <span>
              {title(i.name)}
              {check.blocked.includes(j) && " · Excluído"}
            </span>
            {money(i.amount)}
          </button>
        ))}
        {data.fees > 0 && (
          <div className="line">
            Acréscimos<span>{money(data.fees)}</span>
          </div>
        )}
        {data.discount > 0 && (
          <div className="line">
            Desconto<span>− {money(data.discount)}</span>
          </div>
        )}
        {check.excluded > 0 && (
          <div className="line excluded">
            Itens não cobertos<span>− {money(check.excluded)}</span>
          </div>
        )}
        {check.excess > 0 && (
          <div className="line excluded">
            Excedente do teto<span>− {money(check.excess)}</span>
          </div>
        )}
        <div className="pay">
          <span>
            {pending
              ? "Reembolso sugerido"
              : doc.state === "approved"
                ? "Reembolso aprovado"
                : "Reembolso recusado"}
          </span>
          <b>{money(doc.state === "rejected" ? 0 : check.eligible)}</b>
        </div>
        {pending ? (
          <div className="flex gap-3">
            <button onClick={() => setMode("reject")} disabled={busy}>
              <X />
              Recusar
            </button>
            <button
              className="primary grow"
              disabled={busy}
              onClick={() => (check.eligible ? decide(true) : setMode("edit"))}
            >
              {check.eligible ? (
                <>
                  <Check />
                  Aprovar {money(check.eligible)}
                </>
              ) : (
                <>
                  <PencilLine />
                  Corrigir dados
                </>
              )}
            </button>
          </div>
        ) : (
          <div className="note">
            {doc.events[0].reason || "Aprovação registrada"} ·{" "}
            {new Date(doc.events[0].at).toLocaleString("pt-BR")}
          </div>
        )}
      </div>
      {mode && (
        <Modal
          name={
            (
              {
                zoom: "Comprovante",
                ocr: "Texto extraído",
                log: "Histórico",
                edit: "Corrigir leitura",
                reject: "Recusar nota",
              } as Record<string, string>
            )[mode]
          }
          large={mode === "zoom"}
          close={() => setMode("")}
        >
          {error && <p className="bad">{error}</p>}
          {mode === "zoom" && (
            <>
              {img}
              <p className="mt-3 text-center">{line?.text}</p>
            </>
          )}
          {mode === "edit" && (
            <EditForm
              data={data}
              policy={doc.policy}
              busy={busy}
              save={async (d) => {
                if (await save(d)) setMode("");
              }}
            />
          )}
          {mode === "reject" && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (await decide(false, reason)) setMode("");
              }}
            >
              <label>
                Motivo da recusa
                <textarea
                  required
                  maxLength={400}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              </label>
              <button
                className="primary w-full mt-4"
                disabled={busy || !reason.trim()}
              >
                Confirmar recusa
              </button>
            </form>
          )}
          {mode === "ocr" && (
            <>
              <p className="note">
                <ImageIcon />
                {doc.name} · {doc.source}
              </p>
              <pre>
                {lines.map((l) => l.text).join("\n") ||
                  "Nenhum texto identificado."}
              </pre>
            </>
          )}
          {mode === "log" &&
            doc.events.map((e, i) => (
              <div key={i} className="event">
                <strong>
                  {
                    (
                      {
                        edit: "Leitura corrigida",
                        import: "Nota recebida",
                        approved: "Aprovada",
                        rejected: "Recusada",
                      } as Record<string, string>
                    )[e.action]
                  }
                </strong>
                <p>
                  {new Date(e.at).toLocaleString("pt-BR")} ·{" "}
                  {e.reason || e.source || "Revisão manual"}
                </p>
                {e.previous && (
                  <details>
                    <summary>Valores anteriores em centavos</summary>
                    <pre>{JSON.stringify(e.previous, null, 2)}</pre>
                  </details>
                )}
              </div>
            ))}
        </Modal>
      )}
    </aside>
  );
}
