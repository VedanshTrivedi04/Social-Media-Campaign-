import { http, HttpResponse } from 'msw';
import { API_BASE_URL } from '@/api/client';
import { mockBrand, mockCampaign, mockPost, mockUser } from '@/test/fixtures/campaignFixtures';

export const defaultHandlers = [
  http.get(`${API_BASE_URL}/api/v1/me`, () => HttpResponse.json(mockUser)),
  http.get(`${API_BASE_URL}/api/v1/brands`, () =>
    HttpResponse.json({ items: [mockBrand], next_cursor: null }),
  ),
  http.get(`${API_BASE_URL}/api/v1/brands/brand-1/personas`, () =>
    HttpResponse.json({ items: [], next_cursor: null }),
  ),
  http.get(`${API_BASE_URL}/api/v1/brands/brand-1/products`, () =>
    HttpResponse.json({ items: [], next_cursor: null }),
  ),
  http.get(`${API_BASE_URL}/api/v1/campaigns`, () =>
    HttpResponse.json({ items: [mockCampaign], next_cursor: null }),
  ),
  http.get(`${API_BASE_URL}/api/v1/campaigns/camp-1/calendar`, () =>
    HttpResponse.json({ campaign: mockCampaign, strategy: null, posts: [mockPost] }),
  ),
  http.get(`${API_BASE_URL}/api/v1/posts/post-1`, () => HttpResponse.json(mockPost)),
  http.get(`${API_BASE_URL}/api/v1/posts/post-1/versions`, () =>
    HttpResponse.json({ items: [], next_cursor: null }),
  ),
];
