export interface User {
  id: number;
  username: string;
  is_active: boolean;
  roles: string[];
  created_at: string;
}

export interface Role {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
}

export interface Facet {
  id: number;
  name: string;
  description: string | null;
  created_at: string;
}

export interface Permission {
  role_id: number;
  facet_id: number;
}

export interface SearchResult {
  id: number;
  facet_name: string;
  content_text: string;
  source_label: string | null;
  distance: number;
}

export interface VectorRecord {
  id: number;
  facet_id: number;
  facet_name: string;
  content_text: string;
  source_label: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface MeResponse {
  id: number;
  username: string;
  is_active: boolean;
  roles: string[];
  facets: string[];
}
