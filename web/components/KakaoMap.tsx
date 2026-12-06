"use client";

import { useEffect, useRef, useState } from "react";

/* eslint-disable @typescript-eslint/no-explicit-any */
declare global {
  interface Window {
    kakao?: any;
  }
}

export type Pin = {
  key: string;
  name: string;
  lat: number;
  lng: number;
  count: number;
  allPrivate: boolean;
  allUnconfirmed: boolean;
  unconfirmed: number; // 그 가운데 '공지 확인불가' 항목 수
};

export type PinGroup = { keys: string[]; name: string };
/** 내가 고른 관심 스팟. 지도에 별로 보인다. */
export type Star = { id: string; name: string; lat: number; lng: number };
type Point = { lat: number; lng: number };
const NO_STARS: Star[] = [];
const NO_POINTS: Point[] = [];

type Cluster = Pin & { keys: string[]; x: number; y: number; places: number };

const KEY = process.env.NEXT_PUBLIC_MAP_KEY;
// 화면에서 이보다 가까운 핀은 하나로 묶는다 (핀 하나의 크기: 가로 44, 세로 48)
const MERGE_X = 40;
const MERGE_Y = 44;
let sdk: Promise<void> | null = null;

function loadSdk(): Promise<void> {
  sdk ??= new Promise<void>((resolve, reject) => {
    if (!KEY) return reject(new Error("지도 키가 설정되지 않았습니다."));
    const s = document.createElement("script");
    s.src = `https://dapi.kakao.com/v2/maps/sdk.js?appkey=${KEY}&autoload=false`;
    s.async = true;
    s.onload = () => {
      if (!window.kakao?.maps) return reject(new Error("지도를 불러오지 못했습니다."));
      window.kakao.maps.load(() => resolve());
    };
    s.onerror = () => reject(new Error("지도를 불러오지 못했습니다."));
    document.head.appendChild(s);
  });
  return sdk;
}

/** 지도. 장소마다 아이콘 하나, 항목 수를 숫자로 보인다. 화면에서 겹치는 아이콘은 묶는다. */
export default function KakaoMap({
  pins,
  selected,
  onSelect,
  stars = NO_STARS,
  onStar,
  fitKey = "",
  fallback = NO_POINTS,
}: {
  pins: Pin[];
  selected: string[];
  onSelect: (group: PinGroup) => void;
  stars?: Star[];
  onStar?: (star: Star) => void;
  fitKey?: string; // 이 값이 바뀌면(지역을 바꾸면) 지도를 새 범위로 다시 맞춘다
  fallback?: Point[]; // 핀이 없을 때 지도를 맞출 좌표들 (그 지역의 다른 행사 장소나 문화시설)
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<any>(null);
  const overlays = useRef<any[]>([]);
  const fitted = useRef(false);
  const fitFor = useRef(fitKey);
  const refit = useRef<() => void>(() => {}); // 마지막으로 맞춘 범위로 다시 맞춘다
  const dragged = useRef(false); // 사용자가 지도를 끌어 옮겼는가 (옮긴 뒤에는 다시 맞추지 않는다)
  const latest = useRef({ pins, selected, onSelect, stars, onStar });
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    latest.current = { pins, selected, onSelect, stars, onStar };
  });

  useEffect(() => {
    let alive = true;

    const draw = () => {
      const { kakao } = window;
      const { pins, selected, onSelect, stars, onStar } = latest.current;
      const proj = map.current.getProjection();
      overlays.current.forEach((o) => o.setMap(null));

      // 항목이 많은 곳부터 자리를 잡고, 화면에서 겹치는 핀을 그쪽으로 묶는다.
      const clusters: Cluster[] = [];
      for (const p of [...pins].sort((a, b) => b.count - a.count)) {
        const pt = proj.containerPointFromCoords(new kakao.maps.LatLng(p.lat, p.lng));
        const near = clusters.find((c) => Math.abs(c.x - pt.x) < MERGE_X && Math.abs(c.y - pt.y) < MERGE_Y);
        if (near) {
          near.keys.push(p.key);
          near.count += p.count;
          near.places += 1;
          near.allPrivate &&= p.allPrivate;
          near.allUnconfirmed &&= p.allUnconfirmed;
          near.unconfirmed += p.unconfirmed;
        } else {
          clusters.push({ ...p, keys: [p.key], x: pt.x, y: pt.y, places: 1 });
        }
      }

      const STAR =
        '<svg class="pin-star" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5-5.8-3.1-5.8 3.1 1.1-6.5-4.7-4.6 6.5-.9z" fill="#FFD45C" stroke="#15172B" stroke-width="1.5" stroke-linejoin="round"/></svg>';
      // 관심 스팟이 핀과 같은 자리면 그 핀에 별을 걸치고, 아니면 '행사 없음' 핀을 따로 그린다.
      const starred = new Set<Cluster>();
      const lonely: (Star & { x: number; y: number })[] = [];
      for (const s of stars) {
        const pt = proj.containerPointFromCoords(new kakao.maps.LatLng(s.lat, s.lng));
        const near = clusters.find((c) => Math.abs(c.x - pt.x) < MERGE_X && Math.abs(c.y - pt.y) < MERGE_Y);
        if (near) starred.add(near);
        else if (!lonely.some((l) => l.id === s.id || (Math.abs(l.x - pt.x) < MERGE_X && Math.abs(l.y - pt.y) < MERGE_Y)))
          lonely.push({ ...s, x: pt.x, y: pt.y });
      }

      // 물방울 모양의 작은 핀: 안에는 건수만 적고, 장소 이름은 고른 핀과 마우스를 올린 핀에만 이름표로 보인다.
      // (2026-12-06 3차 베타테스트: 이름까지 적힌 넓은 알약이 지도를 덮는다는 의견)
      const place = (cls: string, num: string, name: string, star: boolean, at: Point, z: number, onClick: () => void) => {
        const el = document.createElement("button");
        el.type = "button";
        el.className = cls;
        const body = document.createElement("span");
        body.className = "pin-body";
        const count = document.createElement("span");
        count.className = num.length > 2 ? "pin-num pin-num-small" : "pin-num";
        count.textContent = num;
        const tag = document.createElement("span");
        tag.className = "pin-name";
        tag.textContent = name.length > 16 ? `${name.slice(0, 15)}…` : name;
        el.append(body, count, tag);
        if (star) el.insertAdjacentHTML("beforeend", STAR);
        el.addEventListener("click", onClick);
        const overlay = new kakao.maps.CustomOverlay({
          position: new kakao.maps.LatLng(at.lat, at.lng),
          content: el,
          yAnchor: 1, // 핀의 뾰족한 끝이 그 장소를 가리킨다
          clickable: true,
          zIndex: z,
        });
        // 마우스를 올린 핀의 이름표가 옆 핀에 가리지 않게 잠깐 맨 위로 올린다.
        el.addEventListener("mouseenter", () => overlay.setZIndex(20));
        el.addEventListener("mouseleave", () => overlay.setZIndex(z));
        overlay.setMap(map.current);
        return { el, overlay };
      };

      overlays.current = clusters.map((c) => {
        const name = c.places > 1 ? `${c.name} 외 ${c.places - 1}곳` : c.name;
        const active = c.keys.some((k) => selected.includes(k));
        const mine = starred.has(c);
        const cls = ["pin", c.allPrivate ? "pin-private" : "pin-public", c.allUnconfirmed ? "pin-unconfirmed" : "", active ? "pin-active" : ""].join(" ");
        const { el, overlay } = place(cls, String(c.count), name, mine, c, active ? 10 : 2, () => onSelect({ keys: c.keys, name }));
        const note = `${c.unconfirmed ? ` (공지 확인불가 ${c.unconfirmed}건 포함)` : ""}${mine ? ", 관심 스팟" : ""}`;
        el.title = `${name} ${c.count}건${note}`;
        el.setAttribute("aria-label", `${name}, 항목 ${c.count}건${note}`);
        return overlay;
      });
      for (const s of lonely) {
        const { el, overlay } = place("pin pin-zero", "0", s.name, true, s, 1, () => onStar?.(s));
        el.title = `관심 스팟 ${s.name}: 이 기간에 열리는 행사 없음`;
        el.setAttribute("aria-label", `관심 스팟 ${s.name}, 이 기간에 열리는 행사 없음`);
        overlays.current.push(overlay);
      }
    };

    loadSdk()
      .then(() => {
        if (!alive || !box.current) return;
        const { kakao } = window;
        // 처음 보이는 위치일 뿐이다. 항목이 들어오면 그 범위로 맞춘다.
        map.current = new kakao.maps.Map(box.current, {
          center: new kakao.maps.LatLng(37.5759, 126.9769),
          level: 5,
        });
        map.current.addControl(new kakao.maps.ZoomControl(), kakao.maps.ControlPosition.RIGHT);
        // 확대·이동이 끝날 때마다 묶음을 다시 계산한다.
        kakao.maps.event.addListener(map.current, "idle", draw);
        (map.current as any).__draw = draw;
        setReady(true);
      })
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, []);

  useEffect(() => {
    if (!ready) return;
    const { kakao } = window;
    if (fitFor.current !== fitKey) {
      fitFor.current = fitKey;
      fitted.current = false;
      dragged.current = false;
    }
    // 핀이 있으면 핀으로, 없으면 그 지역의 다른 좌표로 맞춘다. 관심 스팟은 다른 지역에 있을 수 있어 쓰지 않는다.
    const points: Point[] = pins.length ? pins : fallback;
    if (!fitted.current && points.length) {
      const bounds = new kakao.maps.LatLngBounds();
      points.forEach((p) => bounds.extend(new kakao.maps.LatLng(p.lat, p.lng)));
      // 지도 칸이 작으면(휴대전화) 여백을 줄인다. 칸 크기를 다시 재고 맞춰야 핀이 아래로 잘리지 않는다.
      refit.current = () => {
        const small = (box.current?.clientHeight ?? 999) < 420;
        map.current.relayout();
        // 위쪽은 범례와 핀의 키(48px)만큼 비운다. 핀이 작아져 옆과 아래 여백은 적게 둔다.
        map.current.setBounds(bounds, small ? 72 : 96, small ? 26 : 40, small ? 22 : 40, small ? 26 : 40);
      };
      refit.current();
      fitted.current = true;
    }
    latest.current = { pins, selected, onSelect, stars, onStar };
    map.current.__draw();
  }, [ready, pins, selected, onSelect, stars, onStar, fitKey, fallback]);

  // 지도 칸의 크기가 바뀌면(처음 그릴 때의 자리 잡기, 화면 돌리기, 주소창 접힘) 지도에 알리고,
  // 사용자가 지도를 끌어 옮기기 전이면 핀이 모두 보이게 다시 맞춘다 (2026-12-05 2차 베타테스트: 390px 에서 핀이 아래로 잘림).
  useEffect(() => {
    if (!ready || !box.current) return;
    const { kakao } = window;
    const onDrag = () => {
      dragged.current = true;
    };
    kakao.maps.event.addListener(map.current, "dragstart", onDrag);
    const watch = new ResizeObserver(() => {
      if (dragged.current) map.current.relayout();
      else refit.current();
    });
    watch.observe(box.current);
    return () => {
      watch.disconnect();
      kakao.maps.event.removeListener(map.current, "dragstart", onDrag);
    };
  }, [ready]);

  return (
    <div className="relative h-full w-full bg-[#e9ebf0]">
      <div ref={box} className="h-full w-full" />
      {error && (
        <div className="absolute inset-0 grid place-items-center p-6 text-center text-[15px] text-meta">
          <p>
            {error}
            <br />
            ‘목록으로 보기’에서 모든 항목을 볼 수 있습니다.
          </p>
        </div>
      )}
    </div>
  );
}
