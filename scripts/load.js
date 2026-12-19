// k6 run -e BASE_URL=http://HOST -e RATE=10 -e DURATION=6m scripts/load.js
import http from 'k6/http';
import { check } from 'k6';
export const options = {
  scenarios: { steady: { executor: 'constant-arrival-rate', rate: Number(__ENV.RATE || 10), timeUnit: '1s',
    duration: __ENV.DURATION || '6m', preAllocatedVUs: 20, maxVUs: 100 } },
};
export default function () {
  const id = `T-${String(1 + Math.floor(Math.random() * 20)).padStart(5, '0')}`;
  const r = http.get(`${__ENV.BASE_URL}/tickets/${id}`);
  check(r, { 'status 200': (x) => x.status === 200 });
}
