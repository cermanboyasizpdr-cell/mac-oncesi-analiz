function hashHue(name: string): number {
  let h = 0;
  for (let i = 0; i < name.length; i += 1) {
    h = (h * 31 + name.charCodeAt(i)) % 360;
  }
  return h;
}

function teamInitials(name: string): string {
  const parts = name
    .replace(/\([^)]*\)/g, "")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return "TM";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function TeamCrest({ name, size = 28 }: { name: string; size?: number }) {
  const hue = hashHue(name);
  const initials = teamInitials(name);
  return (
    <span
      aria-hidden="true"
      style={{
        width: size,
        height: size,
        backgroundColor: `hsl(${hue} 38% 18%)`,
        borderColor: `hsl(${hue} 42% 34%)`,
        color: `hsl(${hue} 70% 82%)`,
      }}
      className="inline-flex shrink-0 items-center justify-center rounded border font-mono text-[10px] font-bold tracking-tight"
    >
      {initials}
    </span>
  );
}
