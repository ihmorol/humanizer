import { ImageResponse } from "next/og";
import { SITE } from "@/lib/site";

// The picture under a shared link: the home page's first words. Made once, at the build, with the font that
// comes with next/og. Latin letters only: for others it would ask Google for a font.
export const alt = `${SITE.name}. ${SITE.tagline}`;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function LinkPreview() {
  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "64px 72px",
          background: "#1a1a1a",
          color: "#ffffff",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 22, fontSize: 40 }}>
          <svg width="64" height="64" viewBox="0 0 32 32">
            <rect width="32" height="32" rx="7" fill="#d3b0f2" />
            <g fill="none" stroke="#141414" strokeWidth="2.2" strokeLinecap="round">
              <path d="M7 8.5c7 0 5.5 7.5 12 7.5" />
              <path d="M7 16h12" />
              <path d="M7 23.5c7 0 5.5-7.5 12-7.5" />
            </g>
            <circle cx="22.5" cy="16" r="3.2" fill="#141414" />
          </svg>
          {SITE.name}
        </div>
        <div style={{ display: "flex", flexDirection: "column", fontSize: 124, lineHeight: 1.12, letterSpacing: "-0.05em" }}>
          <div style={{ display: "flex" }}>Reads human.</div>
          <div style={{ display: "flex", alignItems: "center", gap: 28 }}>
            14% stays
            <div style={{ display: "flex", padding: "0 24px 6px", borderRadius: 24, background: "#d3b0f2", color: "#141414" }}>14%</div>
          </div>
        </div>
        <div style={{ display: "flex", fontSize: 30, color: "#dcdcdc" }}>{SITE.tagline}</div>
      </div>
    ),
    size,
  );
}
