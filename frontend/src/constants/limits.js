export const LIMITS = Object.freeze({
  groupName: { min: 3, max: 60 },
  displayName: { min: 1, max: 40 },
  budget: { min: 0, max: 100000 },
  wishlist: { maxItems: 20, itemMax: 80 },
  exclusions: { maxItems: 10 },
  winterWish: { min: 1, max: 140 },
  participants: { min: 3, max: 40 },
});

export const GROUP_STATUSES = Object.freeze(['OPEN', 'DRAWN', 'REVEALING', 'COMPLETED']);
