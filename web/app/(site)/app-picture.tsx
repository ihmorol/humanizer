import { Download, FileText, Help, Plus } from "@/app/icons";
import { Approved, Mark, StatusTrack } from "@/app/ui";

const ORDERS = [
  { group: "Waiting for you", rows: [["supplier-proposal.docx", "bg-warn"]] },
  { group: "In progress", rows: [["board-email.pdf", "bg-busy"], ["tender-response.docx", "bg-busy"]] },
  { group: "Finished", rows: [["q3-operations-report.docx", "bg-ok"]] },
];

/** The app as the customer sees it when an order is delivered. A picture: nothing in it can be pressed. */
export function AppPicture() {
  return (
    <div
      role="img"
      aria-label="Example of an order page: the order is placed, paid, processed, reviewed and delivered, and the document is ready to download."
      className="aura p-4 sm:p-10 lg:px-16 lg:pt-14 lg:pb-0"
    >
      <div aria-hidden="true" className="flex overflow-hidden border border-line bg-page font-sans text-sm shadow-(--shadow-sheet)">
        <div className="hidden w-16 shrink-0 flex-col items-center gap-3 border-r border-line bg-frame py-4 text-[11.5px] font-medium text-fg-2 md:flex">
          <Mark />
          {[
            [Plus, "New"],
            [FileText, "Orders"],
          ].map(([Icon, label]) => {
            const I = Icon as typeof Plus;
            const on = label === "Orders";
            return (
              <span key={label as string} className={`flex flex-col items-center gap-0.5 ${on ? "text-fg" : ""}`}>
                <span className={`flex size-9 items-center justify-center rounded-xl ${on ? "bg-select" : ""}`}>
                  <I width={20} height={20} />
                </span>
                {label as string}
              </span>
            );
          })}
          <span className="mt-auto flex flex-col items-center gap-0.5">
            <Help width={20} height={20} />
            Help
          </span>
        </div>
        <div className="hidden w-60 shrink-0 border-r border-line bg-frame px-2 py-4 lg:block">
          <p className="px-2.5 pb-4 text-[15px] font-semibold">Orders</p>
          {ORDERS.map((g) => (
            <div key={g.group} className="pb-4">
              <p className="px-2.5 pb-1 text-xs text-fg-3">{g.group}</p>
              {g.rows.map(([name, dot]) => (
                <p
                  key={name}
                  className={`flex h-9 items-center gap-2.5 rounded-[9.6px] px-2.5 font-medium ${name.startsWith("q3") ? "bg-select" : ""}`}
                >
                  <span className={`size-2 shrink-0 rounded-full ${dot}`} />
                  <span className="truncate">{name}</span>
                </p>
              ))}
            </div>
          ))}
        </div>
        <div className="min-w-0 flex-1 space-y-5 p-5 sm:p-9">
          <div>
            <p className="pb-1 text-fg-3">
              My orders / <span className="code">A1B2C3D4</span>
            </p>
            <p className="truncate text-xl font-semibold tracking-[-0.02em]">q3-operations-report.docx</p>
          </div>
          <div className="rounded-xl border border-line bg-surface p-5">
            <StatusTrack status="delivered" />
          </div>
          <div className="rounded-xl border border-line bg-surface p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <p className="flex items-center gap-3 text-base font-semibold">
                <Approved size={32} />
                Your document is ready
              </p>
              <p className="figure text-fg-3">
                <span className="text-2xl font-semibold tracking-[-0.02em] text-fg">93%</span> human score
              </p>
            </div>
            <p className="mt-5 inline-flex h-9 items-center gap-2 rounded-[9.6px] bg-ink px-3.5 font-semibold text-ink-fg">
              <Download />
              Download DOCX
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
