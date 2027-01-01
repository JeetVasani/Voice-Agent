import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Form Saathi",
  description: "Fill in a form by talking, in your own language",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
