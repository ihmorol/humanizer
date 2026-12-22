import { SiteShell } from "./(site)/site-shell";
import { Missing } from "./missing";

export default function NotFound() {
  return (
    <SiteShell>
      <div className="wrap py-20 sm:py-28">
        <Missing />
      </div>
    </SiteShell>
  );
}
