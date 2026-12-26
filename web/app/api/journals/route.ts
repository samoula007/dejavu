import { journals } from "@/lib/db";
export async function GET() { return Response.json(await journals(), { headers: { "Cache-Control": "public, max-age=3600" } }); }
