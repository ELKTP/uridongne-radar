"use client";

// 이 화면들은 오늘 날짜(한국 시간)와 브라우저 주소를 읽으므로 브라우저에서만 그린다.
import dynamic from "next/dynamic";

function Loading() {
  return <p className="p-6 text-[15px] text-meta">불러오는 중…</p>;
}

export const MapHome = dynamic(() => import("./MapHome"), { ssr: false, loading: Loading });
export const ItemBrowser = dynamic(() => import("./ItemBrowser"), { ssr: false, loading: Loading });
export const ReportForm = dynamic(() => import("./ReportForm"), { ssr: false, loading: Loading });
export const Metrics = dynamic(() => import("./Metrics"), { ssr: false, loading: Loading });
export const MyPage = dynamic(() => import("./MyPage"), { ssr: false, loading: Loading });
export const WeekCalendar = dynamic(() => import("./WeekCalendar"), { ssr: false, loading: Loading });
export const SpotsPage = dynamic(() => import("./SpotsPage"), { ssr: false, loading: Loading });
