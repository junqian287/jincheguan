export function getAssistantTimeGreeting(date: Date = new Date()) {
  const hour = date.getHours();
  if (hour >= 5 && hour < 9) return "早上好";
  if (hour >= 11 && hour < 14) return "中午好";
  if (hour >= 14 && hour < 18) return "下午好";
  if (hour >= 18 || hour < 5) return "晚上好";
  return "上午好";
}
