import type { Metadata, Viewport } from "next";
import Header from "@/components/Header";
import "./globals.css";

export const metadata: Metadata = {
  title: "우리동네레이다 — 종로구 행사와 혜택",
  description:
    "내 생활권과 관심 장소의 행사와 혜택을 찾아 확인하고 지도에 보여 주는 시범 서비스. 무엇을 어디까지 확인했는지 밝힙니다.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className="h-full">
      <body className="flex h-full flex-col">
        <Header />
        <main className="min-h-0 flex-1">{children}</main>
      </body>
    </html>
  );
}
