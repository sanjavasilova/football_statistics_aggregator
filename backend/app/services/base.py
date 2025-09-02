from abc import ABC, abstractmethod
from typing import Dict


class DataSource(ABC):

    @abstractmethod
    async def fetch_data(self) -> Dict:
        pass

    @abstractmethod
    async def process_data(self, raw_data: Dict) -> Dict:
        pass

    @abstractmethod
    async def cleanup(self):
        pass