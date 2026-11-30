import { ItemBrowser } from "@/components/client";

export const metadata = { title: "지난 행사 — 우리동네레이다" };

export default function PastPage() {
  return <ItemBrowser mode="past" />;
}
