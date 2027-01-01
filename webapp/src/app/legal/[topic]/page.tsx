import Link from "next/link";
import { notFound } from "next/navigation";
import { LEGAL_TITLES, LegalBody } from "@/components/Legal";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";

/** The same documents as in Settings, readable without an account. */
export async function generateMetadata({ params }: { params: Promise<{ topic: string }> }) {
  return { title: LEGAL_TITLES[(await params).topic] ?? "Not found" };
}
export default async function LegalPage({ params }: { params: Promise<{ topic: string }> }) {
  const { topic } = await params;
  if (!LEGAL_TITLES[topic]) notFound();
  return <main className="wide-form"><header className="row between"><Link href="/" aria-label="FastBet home"><Logo /></Link><ThemeToggle /></header><h1>{LEGAL_TITLES[topic]}</h1><LegalBody topic={topic} /></main>;
}
