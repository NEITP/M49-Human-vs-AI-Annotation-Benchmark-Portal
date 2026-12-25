import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';

export const options = {
  vus: 20,
  duration: '20s',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<200'],
  },
};

export function setup() {
  const res = http.get(`${BASE_URL}/runs`);
  check(res, { 'setup /runs 200': (r) => r.status === 200 });
  const runs = res.json();
  if (!Array.isArray(runs) || runs.length < 1) {
    throw new Error('No runs available at BASE_URL');
  }
  const primary = runs[0].run_id;
  const secondary = runs.length > 1 ? runs[1].run_id : primary;
  const imgRes = http.get(`${BASE_URL}/runs/${primary}/images`);
  const images = imgRes.json();
  const imageId = Array.isArray(images) && images.length ? images[0].id : 1;
  return { primary, secondary, imageId };
}

export default function (data) {
  const { primary, secondary, imageId } = data;
  const batch = http.batch([
    ['GET', `${BASE_URL}/health`],
    ['GET', `${BASE_URL}/runs`],
    ['GET', `${BASE_URL}/runs/${primary}/metrics`],
    ['GET', `${BASE_URL}/runs/${primary}/images`],
    ['GET', `${BASE_URL}/runs/${primary}/images/${imageId}`],
    ['GET', `${BASE_URL}/runs/${primary}/diagnostics`],
    ['GET', `${BASE_URL}/runs/${primary}/verify`],
    ['GET', `${BASE_URL}/runs/compare?baseline=${primary}&candidate=${secondary}`],
  ]);
  for (const res of batch) {
    check(res, { 'status 200': (r) => r.status === 200 });
  }
  sleep(0.1);
}
