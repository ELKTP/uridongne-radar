"use client";

import { useEffect, useRef, useState } from "react";

/* eslint-disable @typescript-eslint/no-explicit-any */
declare global {
  interface Window {
    kakao?: any;
  }
}

export type Pin = {
  placeId: string;
  name: string;
  lat: number;
  lng: number;
  count: number;
  allPrivate: boolean;
  allUnconfirmed: boolean;
};

const KEY = process.env.NEXT_PUBLIC_MAP_KEY;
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

/** 지도. 장소마다 아이콘 하나, 그 장소의 항목 수를 숫자로 보인다. */
export default function KakaoMap({
  pins,
  selected,
  onSelect,
}: {
  pins: Pin[];
  selected: string | null;
  onSelect: (placeId: string) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<any>(null);
  const overlays = useRef<any[]>([]);
  const fitted = useRef(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    loadSdk()
      .then(() => {
        if (!alive || !box.current) return;
        const { kakao } = window;
        // 처음 보이는 위치일 뿐이다. 항목이 들어오면 그 범위로 맞춘다.
        map.current = new kakao.maps.Map(box.current, {
          center: new kakao.maps.LatLng(37.5759, 126.9769),
          level: 5,
        });
        map.current.addControl(
          new kakao.maps.ZoomControl(),
          kakao.maps.ControlPosition.RIGHT,
        );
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
    overlays.current.forEach((o) => o.setMap(null));
    overlays.current = pins.map((p) => {
      const el = document.createElement("button");
      el.type = "button";
      el.className = [
        "pin",
        p.allPrivate ? "pin-private" : "pin-public",
        p.allUnconfirmed ? "pin-unconfirmed" : "",
        p.placeId === selected ? "pin-active" : "",
      ].join(" ");
      el.textContent = String(p.count);
      el.title = `${p.name} ${p.count}건`;
      el.setAttribute("aria-label", `${p.name}, 항목 ${p.count}건`);
      el.addEventListener("click", () => onSelect(p.placeId));
      const overlay = new kakao.maps.CustomOverlay({
        position: new kakao.maps.LatLng(p.lat, p.lng),
        content: el,
        yAnchor: 0.5,
        clickable: true,
        zIndex: p.placeId === selected ? 10 : 1,
      });
      overlay.setMap(map.current);
      return overlay;
    });

    if (!fitted.current && pins.length) {
      const bounds = new kakao.maps.LatLngBounds();
      pins.forEach((p) => bounds.extend(new kakao.maps.LatLng(p.lat, p.lng)));
      map.current.setBounds(bounds, 60, 60, 60, 60);
      fitted.current = true;
    }
  }, [ready, pins, selected, onSelect]);

  return (
    <div className="relative h-full w-full bg-[#e9e7df]">
      <div ref={box} className="h-full w-full" />
      {error && (
        <div className="absolute inset-0 grid place-items-center p-6 text-center text-sm text-muted">
          <p>
            {error}
            <br />
            아래 ‘목록으로 보기’에서 모든 항목을 볼 수 있습니다.
          </p>
        </div>
      )}
    </div>
  );
}
