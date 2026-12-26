import { Home } from "@/components/plates";
import { getOverview, getPlates, getSamples } from "@/lib/db";

export default async function HomePage() {
  const [o, plates] = await Promise.all([getOverview(), getPlates()]);
  return <Home o={o} plates={plates} rows={await getSamples(18, plates.map((p) => p.id))} />;
}
