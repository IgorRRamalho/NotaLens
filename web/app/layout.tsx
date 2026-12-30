import "@fontsource-variable/bricolage-grotesque/index.css";
import "@fontsource/ibm-plex-mono/500.css";
import "@fontsource-variable/inter/index.css";
import "./style.css";
export const metadata = {
  title: "NotaLens · Conferência de despesas",
  description:
    "Confira comprovantes e aplique a política de reembolso em seu servidor.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
