import type { Metadata, Viewport } from "next";
import { Hahmlet, Noto_Sans_KR } from "next/font/google";
import Header, { BottomNav } from "@/components/Header";
import "./globals.css";

// 글꼴은 빌드할 때 받아 우리 서버에서 내보낸다 (이용자의 브라우저가 구글에 요청하지 않는다).
const noto = Noto_Sans_KR({ weight: ["400", "600", "700", "800"], subsets: ["latin"], variable: "--font-noto", display: "swap" });
const hahmlet = Hahmlet({ weight: ["700", "800", "900"], subsets: ["latin"], variable: "--font-hahmlet", display: "swap" });

export const metadata: Metadata = {
  title: "우리동네레이다 — 우리 동네 행사와 혜택",
  description:
    "내 생활권과 관심 스팟의 행사와 혜택을 찾아 확인하고 지도에 보여 주는 서비스. 무엇을 어디까지 확인했는지 밝힙니다.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className={`h-full ${noto.variable} ${hahmlet.variable}`}>
      <body className="flex h-full flex-col">
        <Header />
        <main className="min-h-0 flex-1 overflow-y-auto">{children}</main>
        <BottomNav />
      </body>
    </html>
  );
}
