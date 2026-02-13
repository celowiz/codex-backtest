import { cn } from "@/lib/utils";

interface AvatarProps {
  initials: string;
  className?: string;
}

export function Avatar({ initials, className }: AvatarProps) {
  return (
    <div
      className={cn(
        "flex h-10 w-10 items-center justify-center rounded-full border border-border bg-secondary font-mono text-xs font-semibold uppercase text-secondary-foreground",
        className,
      )}
    >
      {initials}
    </div>
  );
}
