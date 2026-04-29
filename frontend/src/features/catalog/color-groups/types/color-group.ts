export interface ColorGroup {
  id: string;
  brand: string;
  name: string;
  colors: string[];
  created_at: string;
  updated_at: string;
}

export interface ColorGroupPayload {
  brand: string;
  name: string;
  colors: string[];
}
