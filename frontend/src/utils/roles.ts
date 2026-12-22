import type { Role } from "../types";

export const ROLE_LABEL: Record<Role, string> = {
  public: "Public user", volunteer: "Volunteer", coordinator: "Relief coordinator", admin: "Administrator",
};
export const ROLES: Role[] = ["public", "volunteer", "coordinator", "admin"];

export function hasRole(role: Role | undefined, allowed?: Role[]): boolean {
  if (!allowed) return true;
  return !!role && allowed.includes(role);
}
export const label = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
