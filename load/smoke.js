// Smoke profile for testing the harness only: constant base rate R for 3 minutes.
// Never used in pilot or confirmatory runs.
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
      stages: [{ duration: '3m', target: perMinute(1) }],
    },
  },
};
