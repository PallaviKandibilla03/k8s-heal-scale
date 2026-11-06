// Test-only profile for checking the load connection model: constant base rate R for 7 minutes
// (one pod-kill on frontend at minute 4 via the "realism" fault schedule). Not used in pilot or
// confirmatory runs.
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
      stages: [{ duration: '7m', target: perMinute(1) }],
    },
  },
};
