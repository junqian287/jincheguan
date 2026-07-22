export const VEHICLE_IMAGE_CATEGORIES = [
  "两轮",
  "休闲",
  "货运",
  "汽车",
  "快递专用车",
  "叉车",
] as const;

export type VehicleImageCategory = (typeof VEHICLE_IMAGE_CATEGORIES)[number];

export interface VehicleImageLibraryItem {
  id: string;
  name: string;
  category: VehicleImageCategory;
  imageUrl: string;
}

const CATEGORY_DIRECTORIES: Record<VehicleImageCategory, string> = {
  两轮: "two-wheel",
  休闲: "leisure",
  货运: "cargo",
  汽车: "car",
  快递专用车: "delivery",
  叉车: "forklift",
};

const MODEL_NAMES: Record<VehicleImageCategory, readonly string[]> = {
  两轮: [
    "FY",
    "HS",
    "L6",
    "NZ",
    "T25",
    "冒险家",
    "小乐柠",
    "巴黎",
    "机甲师高速版",
    "梦想家",
    "狂飙",
    "荣耀",
    "虎鲨pro",
    "领域",
  ],
  休闲: [
    "FN",
    "FV",
    "PM-A",
    "PN",
    "PS-1",
    "PV-A",
    "S13",
    "SU7",
    "SU7国礼版",
    "SU7至尊版",
    "V5",
    "卫士",
    "坦克",
    "新途观",
    "星愿",
    "星灿-N",
    "星脉",
    "星辰-M",
    "极光01",
    "梦界M7",
    "熊猫",
    "金冠N8+",
  ],
  货运: [
    "开拓者3",
    "猛犸象",
    "虎王",
    "金20冠军版",
    "金果2",
    "金瑞",
    "金霸自卸",
    "金驰S",
    "锋刃2战神版",
    "锋范",
    "锐腾2荣耀版",
    "锐腾S",
    "锐鹰",
    "骏威",
    "骏威S",
  ],
  汽车: [
    "T90",
    "吉星",
    "吉致",
    "吉途01",
    "吉途03",
    "吉途05",
    "吉途07",
    "吉途吉致",
    "吉途瑞宝",
    "甄冠",
    "米多",
    "艾咪",
    "荣冠",
    "领冠",
  ],
  快递专用车: [
    "保温150",
    "创驰Ⅲ-1",
    "恒达180",
    "恒达Ⅲ150",
    "炫冰HR",
    "特运150",
    "特运180",
    "骏达150",
    "骏达180",
  ],
  叉车: [
    "0.7T自体登高车",
    "1.5T半电动托盘堆垛车",
    "1.5T半电动托盘搬运车",
    "1.6T全电动托盘堆垛车",
    "2.2T全电动托盘搬运车",
    "2T半电动托盘搬运车",
    "3T电动平衡重式叉车",
  ],
};

export const VEHICLE_IMAGE_LIBRARY: VehicleImageLibraryItem[] =
  VEHICLE_IMAGE_CATEGORIES.flatMap((category) =>
    MODEL_NAMES[category].map((name) => ({
      id: `${category}:${name}`,
      name,
      category,
      imageUrl: `/vehicle-image-library/${CATEGORY_DIRECTORIES[category]}/${encodeURIComponent(name)}.avif`,
    }))
  );
