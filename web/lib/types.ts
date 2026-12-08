export type Category =
  | "public_event"
  | "benefit"
  | "private_public_space"
  | "private_private_space";

export type Place = { id: string; name: string; lat: number; lng: number };

export type Item = {
  id: string;
  region_id: string;
  source_id: string | null;
  category: Category;
  subtype: string | null;
  title: string;
  start_date: string | null;
  end_date: string | null;
  time_text: string | null;
  place_id: string | null;
  spot_id: string | null;
  interests: string[];
  place_text: string | null;
  organizer: string | null;
  target_text: string | null;
  cost_text: string | null;
  apply_start: string | null;
  apply_end: string | null;
  apply_method: string | null;
  contact: string | null;
  verify_level: "confirmed" | "unconfirmed";
  state: "active" | "changed" | "cancelled" | "expired" | "hidden";
  mention_count: number;
  caution: string | null;
  poster_path: string | null;
  poster_status: "shown" | "link_only" | "missing";
  poster_source: string | null;
  manual_checked_on: string | null;
  last_verified_at: string;
  place?: Place | null;
  spot?: { name: string } | null; // 지도 표시를 건물·공원 단위로 묶을 때 쓰는 관심 스팟 이름
};

export type ItemLink = { url: string; role: "latest" | "previous"; checked_at: string };
export type DetailLine = { ord: number; kind: string; sentence: string };

export const ITEM_COLUMNS =
  "id,region_id,source_id,category,subtype,title,start_date,end_date,time_text,place_id,spot_id,interests,place_text," +
  "organizer,target_text,cost_text,apply_start,apply_end,apply_method,contact,verify_level," +
  "state,mention_count,caution,poster_path,poster_status,poster_source,manual_checked_on," +
  "last_verified_at";
