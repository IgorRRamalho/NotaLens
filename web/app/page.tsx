"use client";
import { useEffect, useState, useRef } from "react";
import {
  ArrowRight,
  ArrowUpFromLine,
  Check,
  ChevronRight,
  CircleCheck,
  CloudUpload,
  Download,
  FileStack,
  Inbox as Tray,
  LogOut,
  ReceiptText,
  RefreshCw,
  Search,
  ShieldCheck,
  TriangleAlert,
  Utensils,
  CarFront,
  ShoppingBag,
  BedDouble,
  X,
  LoaderCircle,
  Wallet,
  ScanLine,
  LockKeyhole,
} from "lucide-react";
import {
  Detail,
  Inbox,
  Row,
  Policy,
  api,
  money,
  date,
  status,
  states,
  title,
} from "./model";
import { Modal, PolicyForm } from "./forms";
import { Review } from "./review";

function Brand() {
  return (
    <div className="brand">
      <img src="/icon.svg" alt="" />
      NotaLens
    </div>
  );
}
const filters = ["Todas", "Revisar", "Conformes", "Aprovadas", "Recusadas"];
const keys = ["all", "alert", "ready", "approved", "rejected"];
const icons: Record<string, typeof Wallet> = {
  Alimentação: Utensils,
  Transporte: CarFront,
  Compras: ShoppingBag,
  Hospedagem: BedDouble,
};
const errorText = (e: unknown) =>
  e instanceof Error ? e.message : "Falha de conexão.";
const normal = (s: string) =>
  s
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f./ -]/g, "");
function Stats({ docs }: { docs: Row[] }) {
  const sum = (d: Row[]) => d.reduce((a, b) => a + (b.data.total || 0), 0);
  const approved = docs.filter((x) => status(x) === "approved");
  const alert = docs.filter((x) => status(x) === "alert");
  const ready = docs.filter((x) => status(x) === "ready");
  return (
    <section className="stats">
      {(
        [
          [FileStack, "Total recebido", money(sum(docs)), docs.length, "ink"],
          [
            TriangleAlert,
            "Para revisar",
            money(sum(alert)),
            alert.length,
            "alert",
          ],
          [
            ShieldCheck,
            "Dentro da política",
            money(sum(ready)),
            ready.length,
            "ready",
          ],
          [
            CircleCheck,
            "Reembolso aprovado",
            money(approved.reduce((a, b) => a + (b.check.eligible || 0), 0)),
            approved.length,
            "approved",
          ],
        ] as const
      ).map(([Icon, label, value, count, tone]) => (
        <div key={label}>
          <span className={tone}>
            <Icon />
          </span>
          <div>
            <small>{label}</small>
            <div>
              <b>{value}</b>
              <em>
                {count} {count === 1 ? "nota" : "notas"}
              </em>
            </div>
          </div>
        </div>
      ))}
    </section>
  );
}

export default function Home() {
  const [inbox, setInbox] = useState<Inbox | null>(null),
    [selected, setSelected] = useState<number>(),
    [doc, setDoc] = useState<Detail>();
  const [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [mobile, setMobile] = useState(false);
  const [query, setQuery] = useState(""),
    [filter, setFilter] = useState(0),
    [modal, setModal] = useState(""),
    [error, setError] = useState(""),
    [message, setMessage] = useState(""),
    [drag, setDrag] = useState(false);
  const [progress, setProgress] = useState("");
  const upload = useRef<HTMLInputElement>(null);
  const docs = inbox?.receipts || [];
  const rows = docs.filter(
    (r) =>
      (!filter || status(r) === keys[filter]) &&
      normal(
        [
          r.data.vendor,
          r.data.number,
          r.data.cnpj,
          r.data.category,
          r.name,
        ].join(" "),
      ).includes(normal(query)),
  );
  const id = rows.find((x) => x.id === selected)?.id ?? rows[0]?.id;
  const active = rows.find((r) => r.id === id);
  function open(id: number) {
    setError("");
    setQuery("");
    setFilter(0);
    setSelected(id);
    setMobile(true);
  }
  function logout() {
    sessionStorage.removeItem("key");
    setInbox(null);
    setDoc(undefined);
    setError("");
    setSelected(undefined);
    setQuery("");
    setFilter(0);
    setMobile(false);
  }
  const refresh = async (key = sessionStorage.getItem("key")) => {
    const result: Inbox = await api("inbox", {}, false, key);
    sessionStorage.setItem("key", key!);
    setInbox(result);
  };
  useEffect(() => {
    const k = sessionStorage.getItem("key");
    if (k)
      refresh(k)
        .catch((e) => {
          logout();
          setError(errorText(e));
        })
        .finally(() => setLoading(false));
    else setLoading(false);
  }, []);
  useEffect(() => {
    if (!id) return;
    let live = true;
    api("receipts/" + id)
      .then((d) => {
        if (live) setDoc(d);
      })
      .catch((e) => {
        if (live) setError(errorText(e));
      });
    return () => {
      live = false;
    };
  }, [id, inbox]);
  useEffect(() => {
    if (message) {
      const h = setTimeout(() => setMessage(""), 3400);
      return () => clearTimeout(h);
    }
  }, [message]);
  async function run(fn: () => Promise<void>) {
    if (busy) return false;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await fn();
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    } finally {
      setBusy(false);
      setProgress("");
    }
  }
  const send = (files: FileList | null) => {
    if (!files?.length || busy) return;
    const list = Array.from(files);
    run(async () => {
      const errors: string[] = [];
      let last: number | undefined;
      for (const [i, f] of list.entries()) {
        setProgress("Lendo " + (i + 1) + " de " + list.length);
        if (f.size > 12 * 1024 * 1024) {
          errors.push(f.name + " excede 12 MB.");
          continue;
        }
        const body = new FormData();
        body.append("files", f);
        try {
          const r = await api("receipts", { method: "POST", body });
          if (r.receipts.length) last = r.receipts[0].id;
          for (const e of r.errors) errors.push(e.name + " · " + e.error);
        } catch (e) {
          errors.push(f.name + " · " + errorText(e));
        }
      }
      await refresh();
      if (last) open(last);
      if (errors.length) setError(errors.join(" / "));
      else setMessage("Leitura concluída");
    });
  };
  const download = (state: string) =>
    run(async () => {
      const blob = await api("export.csv?state=" + state, {}, true);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "notalens-" + state + ".csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
      setModal("");
    });
  const savePolicy = (p: Policy) =>
    run(async () => {
      await api("policy", { method: "PUT", body: JSON.stringify(p) });
      setModal("");
      await refresh();
      setMessage("Política atualizada");
    });
  if (loading)
    return (
      <main className="login">
        <Brand />
      </main>
    );
  if (!inbox)
    return (
      <main className="login">
        <form
          className="panel"
          onSubmit={(e) => {
            e.preventDefault();
            const key = String(new FormData(e.currentTarget).get("key")).trim();
            run(() => refresh(key));
          }}
        >
          <Brand />
          <h1>Conferência de despesas</h1>
          <p>
            Use a chave de revisão deste servidor para acessar as notas da sua
            equipe.
          </p>
          <label>
            Chave de acesso
            <input
              type="password"
              name="key"
              autoComplete="current-password"
              required
              placeholder="Cole sua chave aqui"
            />
          </label>
          {error && (
            <p className="bad" role="alert">
              {error}
            </p>
          )}
          <button className="primary w-full mt-4" disabled={busy}>
            Acessar painel <ArrowRight />
          </button>
          <p className="note">
            <LockKeyhole />
            Na pasta do projeto, rode <code>./notalens key</code>
          </p>
        </form>
      </main>
    );
  return (
    <div
      className={mobile && id ? "showDetail" : ""}
      onDragOver={(e) => {
        e.preventDefault();
        setDrag(true);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDrag(false);
        send(e.dataTransfer.files);
      }}
    >
      <header>
        <nav className="wrap">
          <Brand />
          <div className="tabs">
            <span>
              <Tray />
              Conferência
            </span>
            <button
              className="plain"
              onClick={() => {
                setModal("policy");
                setError("");
              }}
            >
              <ShieldCheck />
              Política<span> de reembolso</span>
            </button>
          </div>
          <div className="ml-auto flex items-center gap-3">
            <div className="local">
              <i />
              OCR local
            </div>
            <button
              disabled={busy}
              className="plain"
              aria-label="Sair"
              title="Sair"
              onClick={logout}
            >
              <LogOut />
            </button>
          </div>
        </nav>
      </header>
      <main className="wrap">
        <div className="heading">
          <h1>Conferência de notas</h1>
          <div className="flex gap-3">
            <button
              disabled={!docs.length || busy}
              onClick={() => {
                setError("");
                setModal("export");
              }}
            >
              <Download />
              Exportar CSV
            </button>
            <button
              disabled={busy}
              className="primary"
              onClick={() => upload.current?.click()}
            >
              {progress ? (
                <LoaderCircle className="animate-spin" />
              ) : (
                <ArrowUpFromLine />
              )}
              {progress || "Importar notas"}
            </button>
          </div>
        </div>
        <input
          className="hidden"
          ref={upload}
          type="file"
          multiple
          accept="application/pdf,image/png,image/jpeg"
          onChange={(e) => {
            send(e.target.files);
            e.target.value = "";
          }}
        />
        {error && (
          <div className="bad" role="alert">
            {error}
            <button
              className="plain"
              aria-label="Dispensar erro"
              onClick={() => setError("")}
            >
              <X />
            </button>
          </div>
        )}
        {!!docs.length && <Stats docs={docs} />}
        {!docs.length ? (
          <section className="panel empty">
            <div className="scan">
              <ScanLine />
              <ReceiptText />
            </div>
            <h2>Envie os primeiros comprovantes</h2>
            <p>
              Arraste fotos ou PDFs aqui para conferir itens, valores e limites
              de reembolso.
            </p>
            <button disabled={busy} onClick={() => upload.current?.click()}>
              <CloudUpload />
              Selecionar arquivos
            </button>
            <small>JPG, PNG ou PDF · Até 12 MB por arquivo</small>
            <button
              className="link"
              disabled={busy}
              onClick={() => run(() => refresh())}
            >
              <RefreshCw />
              Atualizar fila
            </button>
          </section>
        ) : (
          <div className="workspace">
            <section className="panel queue">
              <div className="bar">
                <h2>Fila de notas</h2>
                <small>{rows.length}</small>
                <span className="grow" />
                <div className="search">
                  <Search />
                  <input
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    aria-label="Buscar notas"
                    placeholder="Buscar nota"
                  />
                </div>
                <button
                  className="plain"
                  aria-label="Atualizar fila"
                  title="Atualizar fila"
                  disabled={busy}
                  onClick={() => run(() => refresh())}
                >
                  <RefreshCw className={busy ? "animate-spin" : ""} />
                </button>
              </div>
              <div className="filters">
                {filters.map((f, i) => (
                  <button
                    key={f}
                    aria-pressed={filter === i}
                    onClick={() => setFilter(i)}
                  >
                    {f}
                  </button>
                ))}
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Fornecedor</th>
                    <th>Emissão</th>
                    <th>Total</th>
                    <th>Status</th>
                    <th aria-label="Abrir" />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => {
                    const Icon = icons[r.data.category] || ReceiptText;
                    return (
                      <tr
                        key={r.id}
                        className={id === r.id ? "selected" : ""}
                        onClick={() => {
                          setSelected(r.id);
                          setMobile(true);
                          setError("");
                        }}
                      >
                        <td>
                          <button className="vendor">
                            <span data-kind={r.data.category}>
                              <Icon />
                            </span>
                            <span>
                              <b>{title(r.data.vendor) || r.name}</b>
                              <small>{r.data.category}</small>
                            </span>
                          </button>
                        </td>
                        <td>{date(r.data.issued)}</td>
                        <td>{money(r.data.total)}</td>
                        <td>
                          <span className={"chip " + status(r)}>
                            <i />
                            {states[status(r)]}
                          </span>
                        </td>
                        <td>
                          <ChevronRight />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {!rows.length && (
                <div className="empty">
                  <p>Nenhuma nota encontrada.</p>
                  <button
                    onClick={() => {
                      setFilter(0);
                      setQuery("");
                    }}
                  >
                    Limpar filtros
                  </button>
                </div>
              )}
            </section>
            {doc && active && doc.id === active.id ? (
              <Review
                key={id}
                doc={doc}
                busy={busy}
                error={error}
                open={open}
                close={() => setMobile(false)}
                save={(data) =>
                  run(async () => {
                    setDoc(
                      await api("receipts/" + doc.id, {
                        method: "PUT",
                        body: JSON.stringify({ version: doc.version, data }),
                      }),
                    );
                    await refresh();
                    setMessage("Leitura corrigida e validada");
                  })
                }
                decide={(approved, reason) =>
                  run(async () => {
                    setDoc(
                      await api("receipts/" + doc.id + "/decision", {
                        method: "POST",
                        body: JSON.stringify({
                          state: approved ? "approved" : "rejected",
                          reason,
                          version: doc.version,
                        }),
                      }),
                    );
                    await refresh();
                    setMessage(
                      approved ? "Aprovação registrada" : "Recusa registrada",
                    );
                    setMobile(false);
                  })
                }
              />
            ) : (
              <div className="panel empty">
                <ReceiptText />
                {active ? "Carregando nota…" : "Selecione uma nota"}
              </div>
            )}
          </div>
        )}
      </main>
      {drag && (
        <div className="drag" onDragLeave={() => setDrag(false)}>
          <b>Solte para conferir os comprovantes</b>
        </div>
      )}
      {message && (
        <div className="toast" role="status">
          <Check />
          {message}
        </div>
      )}
      {modal && (
        <Modal
          name={modal === "policy" ? "Política de reembolso" : "Exportar CSV"}
          close={() => setModal("")}
        >
          {error && <p className="bad">{error}</p>}
          {modal === "policy" ? (
            <PolicyForm policy={inbox.policy} save={savePolicy} busy={busy} />
          ) : (
            <>
              <p className="muted">
                O arquivo inclui o valor original e o reembolso aprovado. A
                exportação considera toda a fila.
              </p>
              <button
                disabled={busy || !docs.some((d) => d.state === "approved")}
                className="primary w-full mt-5"
                onClick={() => download("approved")}
              >
                Apenas aprovadas (
                {docs.filter((d) => d.state === "approved").length})
              </button>
              <button
                className="w-full mt-3"
                disabled={busy}
                onClick={() => download("all")}
              >
                Todas as notas ({docs.length})
              </button>
            </>
          )}
        </Modal>
      )}
    </div>
  );
}
