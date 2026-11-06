// Sustained profile (primary): constant base rate R through warm-up (5 min),
// measured phase (30 min) and cool-down (10 min).
import { action as runAction, perMinute, connectionOptions } from './common.js';

export const action = runAction;

export const options = {
  ...connectionOptions,
  discardResponseBodies: true,
  scenarios: {
    load: {
      executor: 'ramping-arrival-rate',
      exec: 'action',
      startRate: perMinute(1),
      timeUnit: '1m',
      preAllocatedVUs: 50,
      maxVUs: 400,
      stages: [{ duration: '45m', target: perMinute(1) }],
    },
  },
};
