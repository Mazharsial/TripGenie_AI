import Image from "next/image";
import { brand } from "@/lib/brand";

type Size = "sm" | "md" | "lg";

const SIZES: Record<Size, { icon: number; iconCls: string; textCls: string; badgeCls: string }> = {
  sm: {
    icon: 36,
    iconCls: "h-9 w-9",
    textCls: "text-xl",
    badgeCls: "px-2 py-0.5 text-xs",
  },
  md: {
    icon: 44,
    iconCls: "h-11 w-11",
    textCls: "text-2xl sm:text-[26px]",
    badgeCls: "px-2 py-0.5 text-xs",
  },
  lg: {
    icon: 48,
    iconCls: "h-12 w-12",
    textCls: "text-3xl",
    badgeCls: "px-2.5 py-0.5 text-sm",
  },
};

export function BrandLogo({ size = "md", priority = false }: { size?: Size; priority?: boolean }) {
  const s = SIZES[size];
  const isDefaultBrand = brand.name === "TripGenie AI";

  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      <Image
        src={brand.mark}
        alt=""
        width={s.icon}
        height={s.icon}
        priority={priority}
        className={`${s.iconCls} shrink-0 drop-shadow-sm`}
      />
      {isDefaultBrand ? (
        <span className={`inline-flex items-center gap-1.5 font-extrabold tracking-tight leading-none ${s.textCls}`}>
          <span>
            <span className="text-foreground">Trip</span>
            <span className="brand-text-gradient">Genie</span>
          </span>
          <span
            className={`inline-flex items-center rounded-md bg-gradient-to-r from-[#1e95c0] to-[#7c5cfc] font-bold tracking-wide text-white shadow-sm ${s.badgeCls}`}
          >
            AI
          </span>
        </span>
      ) : (
        <span className={`font-extrabold tracking-tight leading-none text-foreground ${s.textCls}`}>
          {brand.name}
        </span>
      )}
    </span>
  );
}
