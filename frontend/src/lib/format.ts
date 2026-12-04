const time = new Intl.DateTimeFormat("en-US", { weekday: "short", hour: "numeric", minute: "2-digit" });
const timeWithZone = new Intl.DateTimeFormat("en-US", {
  weekday: "short",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
  timeZoneName: "short",
});

type DateLike = string | number;

export const formatTime = (value: DateLike) => time.format(new Date(value));
export const formatDate = (value: DateLike) => timeWithZone.format(new Date(value));
export const formatMiles = (miles: number) => `${Math.round(miles).toLocaleString("en-US")} mi`;

export function formatDuration(seconds: number) {
  const minutes = Math.round(seconds / 60);
  return `${Math.floor(minutes / 60)} hr ${minutes % 60} min`;
}
