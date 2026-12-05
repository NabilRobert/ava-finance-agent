"""Who lives in the synthetic world: users, and businesses with their members (I2, I3)."""

import random
import uuid
from dataclasses import dataclass

MIN_MEMBERS_PER_BUSINESS = 2
MAX_MEMBERS_PER_BUSINESS = 5


@dataclass(frozen=True)
class Business:
    business_id: uuid.UUID
    member_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class Population:
    user_ids: tuple[uuid.UUID, ...]
    businesses: tuple[Business, ...]

    def businesses_of(self, user_id: uuid.UUID) -> list[Business]:
        return [business for business in self.businesses if user_id in business.member_ids]

    def owner_ids(self) -> frozenset[uuid.UUID]:
        """Everyone who can own a request: each user and each business."""
        business_ids = {business.business_id for business in self.businesses}
        return frozenset(self.user_ids) | business_ids


def seeded_uuid(rng: random.Random) -> uuid.UUID:
    return uuid.UUID(int=rng.getrandbits(128), version=4)


def build_population(rng: random.Random, user_count: int, business_count: int) -> Population:
    user_ids = tuple(seeded_uuid(rng) for _ in range(user_count))
    businesses: list[Business] = []
    for _ in range(business_count):
        member_count = rng.randint(MIN_MEMBERS_PER_BUSINESS, MAX_MEMBERS_PER_BUSINESS)
        members = tuple(rng.sample(user_ids, k=min(member_count, user_count)))
        businesses.append(Business(business_id=seeded_uuid(rng), member_ids=members))
    return Population(user_ids=user_ids, businesses=tuple(businesses))
