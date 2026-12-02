import Link from "next/link";
import { Metrics } from "@/components/client";

export const metadata = { title: "서비스 안내 — 우리동네레이다" };

export default function AboutPage() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-2xl space-y-6 px-4 py-6 text-sm leading-relaxed">
        <h1 className="text-xl font-bold">서비스 안내</h1>

        <section>
          <h2 className="text-base font-bold">누가 운영하나요</h2>
          <p className="mt-1">
            대학원 수업 프로젝트로 개인이 운영하는 비영리 시범 서비스입니다. 정부나 지자체의
            서비스가 아닙니다. 광고를 싣지 않고, 게시·순서·추천에 대가를 받지 않습니다.
          </p>
        </section>

        <section>
          <h2 className="text-base font-bold">무엇을 보여 주나요</h2>
          <p className="mt-1">
            서울 종로구의 공공 행사·프로그램, 복지·혜택, 공공 공간과 사유 공간의 민간 행사를 모아
            지도에 보여 줍니다. 집회·시위는 싣지 않습니다.
          </p>
        </section>

        <section>
          <h2 className="text-base font-bold">확인 수준</h2>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            <li>
              <strong>공지확인</strong>: 주최·주관·장소 운영 주체의 공식 안내에서 직접 가져온
              항목입니다. 공공 API로 받은 기관 등록 정보도 여기에 속합니다.
            </li>
            <li>
              <strong>공지 확인불가</strong>: 주최 측 공지는 찾지 못했고, 서로 독립된 여러 곳의
              언급을 근거로 실은 항목입니다. 점선 테두리로 구별합니다.
            </li>
          </ul>
          <p className="mt-2">모든 항목은 참여 전에 원문을 확인해 주세요.</p>
        </section>

        <section>
          <h2 className="text-base font-bold">하지 않는 것</h2>
          <p className="mt-1">
            신청을 대행하지 않습니다. 주민등록번호·계좌·인증서를 요구하지 않습니다. 혜택을 받을
            수 있는지 자격을 판정하지 않으며, 대상 요건은 원문 문장을 그대로 옮깁니다.
          </p>
        </section>

        <section>
          <h2 className="text-base font-bold">준비 중인 기능</h2>
          <p className="mt-1">
            알림(웹 푸시), 게시판·SNS의 자동 수집 확대, 서울 밖 지역의 행사 정보는 준비 중입니다. 지금은 로그인 후 항목 저장, 관심 지역·관심 장소·관심 분야 설정, 캘린더 파일 받기를 쓸 수 있습니다. 관심 장소·분야와 맞는 항목은 목록에서 먼저 보이며, 이 순서는 정해진 규칙으로만 계산합니다.
          </p>
        </section>

        <section>
          <h2 className="text-base font-bold">수집 현황과 지표</h2>
          <Metrics />
        </section>

        <section>
          <h2 className="text-base font-bold">연락 창구</h2>
          <p className="mt-1">
            틀린 정보의 정정, 수집 중단, 게시 삭제 요청은{" "}
            <Link href="/report" className="underline">
              제보·신고
            </Link>
            에서 받습니다. 주최 측의 요청은 접수 후 24시간 안에 처리합니다.
          </p>
        </section>
      </div>
    </div>
  );
}
