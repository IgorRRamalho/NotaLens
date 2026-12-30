import { useEffect, useRef, useState } from "react";
import { Plus, X, Trash2, ShieldCheck } from "lucide-react";
import { Info, Policy, api, money } from "./model";

export function Modal({
  name,
  close,
  children,
  large = false,
}: {
  name: string;
  close: () => void;
  children: React.ReactNode;
  large?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      aria-label={name}
      className={large ? "large" : ""}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <div className="flex justify-between items-center mb-5">
        <h2>{name}</h2>
        <button aria-label="Fechar" className="plain" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
function Currency({
  name,
  value,
  label,
}: {
  name: string;
  value: number | null;
  label: string;
}) {
  return (
    <label>
      {label}
      <input
        name={name}
        required
        inputMode="decimal"
        pattern="[0-9]{1,8}([.,][0-9]{1,2})?"
        title="Informe o valor sem separador de milhares"
        placeholder="0,00"
        defaultValue={
          value === null ? "" : (value / 100).toFixed(2).replace(".", ",")
        }
      />
    </label>
  );
}
function cents(form: FormData, name: string) {
  const [a, b = ""] = String(form.get(name)).split(/[.,]/);
  return Number(a) * 100 + Number(b.padEnd(2, "0"));
}
export function PolicyForm({
  policy,
  save,
  busy,
}: {
  policy: Policy;
  save: (p: Policy) => void;
  busy: boolean;
}) {
  const [pending, setPending] = useState(policy);
  const [impact, setImpact] = useState<{
    before: number;
    after: number;
    changed: number;
    pending: number;
  }>();
  const [error, setError] = useState(false);
  function read(form: HTMLFormElement) {
    const d = new FormData(form);
    return {
      days: Number(d.get("days")),
      blocked: String(d.get("blocked"))
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean),
      limits: Object.fromEntries(
        Object.keys(policy.limits).map((k) => [k, cents(d, k)]),
      ),
    };
  }
  useEffect(() => {
    let active = true;
    setError(false);
    setImpact(undefined);
    const timer = setTimeout(() => {
      api("policy/simulate", { method: "POST", body: JSON.stringify(pending) })
        .then((result) => {
          if (active) setImpact(result);
        })
        .catch(() => {
          if (active) setError(true);
        });
    }, 260);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [pending]);
  return (
    <form
      onChange={(e) => setPending(read(e.currentTarget))}
      onSubmit={(e) => {
        e.preventDefault();
        save(read(e.currentTarget));
      }}
    >
      <p className="muted">
        Teto por nota em reais. Use zero para bloquear uma categoria.
      </p>
      <div className="fields">
        {Object.entries(policy.limits).map(([k, v]) => (
          <Currency key={k} name={k} value={v} label={k} />
        ))}
        <label>
          Prazo em dias
          <input
            name="days"
            type="number"
            required
            min={1}
            max={3650}
            defaultValue={policy.days}
          />
        </label>
      </div>
      <label>
        Itens não reembolsáveis, separados por vírgula
        <textarea
          name="blocked"
          rows={3}
          defaultValue={policy.blocked.join(", ")}
        />
      </label>
      <div className="impact" aria-live="polite">
        {impact ? (
          <>
            <b>Simulação · {impact.pending} pendentes</b>
            <div>
              {money(impact.before)} → <strong>{money(impact.after)}</strong>
            </div>
            <span>
              {impact.changed === 1
                ? "1 nota muda"
                : impact.changed + " notas mudam"}{" "}
              de valor ou alerta.
            </span>
          </>
        ) : error ? (
          "Confira os limites e a lista de itens."
        ) : (
          "Calculando impacto…"
        )}
      </div>
      <p className="note">
        <ShieldCheck />
        As mudanças recalculam as notas pendentes e preservam as decisões
        anteriores.
      </p>
      <button disabled={busy} className="primary w-full">
        Salvar política
      </button>
    </form>
  );
}
export function EditForm({
  data,
  policy,
  save,
  busy,
}: {
  data: Info;
  policy: Policy;
  save: (p: Info) => void;
  busy: boolean;
}) {
  const [items, setItems] = useState(() =>
    data.items.map((item, id) => ({ ...item, id })),
  );
  const next = useRef(items.length);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const str = (key: string) => String(f.get(key)).trim();
        save({
          vendor: str("vendor"),
          category: str("category"),
          cnpj: str("cnpj"),
          number: str("number"),
          issued: str("issued") || null,
          total: cents(f, "total"),
          discount: cents(f, "discount"),
          fees: cents(f, "fees"),
          items: items.map((i) => ({
            name: str("n" + i.id),
            amount: cents(f, "a" + i.id),
          })),
        });
      }}
    >
      <div className="fields">
        <label>
          Fornecedor
          <input
            required
            name="vendor"
            maxLength={180}
            defaultValue={data.vendor}
          />
        </label>
        <label>
          CNPJ
          <input name="cnpj" maxLength={32} defaultValue={data.cnpj} />
        </label>
        <label>
          Emissão
          <input name="issued" type="date" defaultValue={data.issued || ""} />
        </label>
        <label>
          Número
          <input name="number" maxLength={60} defaultValue={data.number} />
        </label>
        <label>
          Categoria
          <select name="category" defaultValue={data.category}>
            {Object.keys(policy.limits).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
        <Currency label="Total da nota (R$)" name="total" value={data.total} />
        <Currency label="Desconto (R$)" name="discount" value={data.discount} />
        <Currency label="Acréscimos (R$)" name="fees" value={data.fees} />
      </div>
      {items.map((i) => (
        <div className="editItem" key={i.id}>
          <label>
            Item
            <input
              required
              maxLength={180}
              name={"n" + i.id}
              defaultValue={i.name}
            />
          </label>
          <Currency name={"a" + i.id} label="Valor (R$)" value={i.amount} />
          <button
            className="plain"
            type="button"
            aria-label="Remover item"
            onClick={() => setItems(items.filter((x) => x.id !== i.id))}
          >
            <Trash2 />
          </button>
        </div>
      ))}
      <button
        className="my-3"
        type="button"
        onClick={() =>
          setItems([...items, { name: "", amount: 0, id: next.current++ }])
        }
      >
        <Plus />
        Adicionar item
      </button>
      <button disabled={busy} className="primary w-full">
        Salvar e conferir
      </button>
    </form>
  );
}
