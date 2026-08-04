import "./globals.css";

export const metadata = {
  title: "Painel de Automação Servopa",
  description: "Painel web de automação de lances Servopa (multi-instância)",
};

export default function RootLayout({ children }) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
