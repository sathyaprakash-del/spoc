/*
 * The vertical rail on the far left: ROIzor's own navigation, in its three groups – Set up, Build, Run & prove –
 * with the Optimization studio (this app) pressed. The toggle at its top opens it (each place with its name under its
 * group) or closes it (icons only); src/lib/rail.ts keeps the choice. Light/dark and the account (Log out) sit at the bottom.
 */
import { useState } from "react";
import {
  BriefcaseIcon,
  DashboardIcon,
  MoonIcon,
  PanelLeftCloseIcon,
  PanelLeftOpenIcon,
  SunIcon,
} from "@/lib/icons";
import type { IconData } from "@/lib/icons";

import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { Popover } from "@/components/ui/popover";
import { LogoutIcon, ProfileMenu } from "@/components/ui/profile-menu";
import { Separator } from "@/components/ui/separator";
import { Tooltip } from "@/components/ui/tooltip";
import { navigate } from "@/lib/router";
import { signOut, useSession } from "@/lib/session";
import { useTheme } from "@/lib/theme";
import { Icon } from "./Icon";

export type RailId = "optimization" | "console";

type RailItem = { id: RailId; icon: IconData; label: string; group: string; inStudio?: boolean };

/** ROIzor's navigation, grouped as the app groups it. `inStudio`: it opens something in this prototype */
export const railItems: RailItem[] = [
  { id: "optimization", icon: BriefcaseIcon, label: "Optimization studio", group: "Build", inStudio: true },
  { id: "console", icon: DashboardIcon, label: "Decision console", group: "Run & prove", inStudio: true },
];

/** One rail item: a ghost IconButton with a Tooltip, pressed while it's open */
export function RailButton({ icon, label, active, onClick, disabled, hint }: { icon: IconData; label: string; active?: boolean; onClick?: () => void; disabled?: boolean; hint?: string }) {
  return (
    <Tooltip content={hint ? `${label} – ${hint}` : label} side="right" delay={300}>
      <IconButton variant="ghost" title="" icon={icon} label={label} pressed={active} onClick={onClick} disabled={disabled} aria-current={active ? "page" : undefined} />
    </Tooltip>
  );
}

/** Light or dark */
export function ThemeToggle({ side = "right" }: { side?: "right" | "bottom" }) {
  const { theme, toggle } = useTheme();
  const label = theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
  return (
    <Tooltip content={label} side={side} delay={300}>
      <IconButton variant="ghost" title="" icon={theme === "dark" ? SunIcon : MoonIcon} label={label} onClick={toggle} />
    </Tooltip>
  );
}

/** The account: the signed-in person's Avatar, opening the ProfileMenu (Settings, Log out) to the right */
export function AccountMenu() {
  const [open, setOpen] = useState(false);
  const session = useSession();
  const user = { name: session?.name ?? "Guest", email: session?.email ?? "" };
  return (
    <span className="anchor">
      <Tooltip content={user.name} side="right" delay={300}>
        <Button
          variant="ghost"
          size="md"
          className="rail__account"
          aria-label={`Account: ${user.name}`}
          aria-haspopup="menu"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
        >
          {/* In the label, not the icon slot: that slot is icon-sized and would clip the Avatar */}
          <Avatar name={user.name} size={32} />
        </Button>
      </Tooltip>
      <Popover open={open} onClose={() => setOpen(false)} side="right" align="end" unstyled>
        <ProfileMenu
          name={user.name}
          email={user.email}
          items={[
            {
              id: "logout",
              label: "Log out",
              icon: <LogoutIcon />,
              onSelect: () => {
                setOpen(false);
                signOut();
                navigate("/login");
              },
            },
          ]}
        />
      </Popover>
    </span>
  );
}

/** Opens or closes the rail; it sits at the rail's top, in the same place either way */
function RailToggle({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  const label = open ? "Collapse the menu" : "Expand the menu";
  return (
    <Tooltip content={label} side="right" delay={300}>
      <IconButton variant="ghost" title="" icon={open ? PanelLeftCloseIcon : PanelLeftOpenIcon} label={label} aria-expanded={open} onClick={onToggle} className="rail__toggle" />
    </Tooltip>
  );
}

/** `locked`: the studio's own places show but don't open yet (on the start screen, before there's a use case).
 *  `expanded`: each place with its name under its group's heading; otherwise icons only. `onToggle`: shows the toggle */
export function IconRail({ active, onChange, locked, expanded, onToggle }: { active: RailId; onChange: (id: RailId) => void; locked?: boolean; expanded?: boolean; onToggle?: () => void }) {
  const off = (r: RailItem) => !r.inStudio || (locked && r.id !== "optimization");
  const hint = (r: RailItem) => (!r.inStudio ? "not in this prototype" : locked && r.id !== "optimization" ? "opens once the use case is set up" : undefined);
  if (expanded)
    return (
      <nav className="rail rail--expanded" aria-label="ROIzor">
        {onToggle && (
          <span className="rail__top">
            <RailToggle open onToggle={onToggle} />
          </span>
        )}
        {railItems.map((r, i) => (
          <span key={r.id} className="rail__item">
            {r.group && r.group !== railItems[i - 1]?.group && <span className="rail__group">{r.group}</span>}
            <Tooltip content={hint(r) ? `${r.label} – ${hint(r)}` : r.label} side="right" delay={500}>
              <Button
                variant="ghost"
                size="sm"
                className="rail__link"
                icon={<Icon icon={r.icon} />}
                aria-current={active === r.id ? "page" : undefined}
                disabled={off(r)}
                onClick={() => onChange(r.id)}
              >
                {r.label}
              </Button>
            </Tooltip>
          </span>
        ))}
        <span className="rail__spacer" />
        <span className="rail__foot">
          <ThemeToggle />
          <span className="rail__spacer" />
          <AccountMenu />
        </span>
      </nav>
    );
  return (
    <nav className="rail" aria-label="ROIzor">
      {onToggle && (
        <>
          <RailToggle open={false} onToggle={onToggle} />
          <Separator className="rail__sep" />
        </>
      )}
      {railItems.map((r, i) => (
        <span key={r.id} className="rail__item">
          {/* A line between the groups: Set up, Build, Run & prove */}
          {i > 0 && r.group !== railItems[i - 1].group && <Separator className="rail__sep" aria-label={r.group} />}
          <RailButton icon={r.icon} label={r.label} active={active === r.id} onClick={() => onChange(r.id)} disabled={off(r)} hint={hint(r) ?? (r.group || undefined)} />
        </span>
      ))}
      <span className="rail__spacer" />
      <ThemeToggle />
      <Separator className="rail__sep" />
      <AccountMenu />
    </nav>
  );
}
