from __future__ import annotations

import json

import requests

from .models import PatentCandidate


CPRS_BASE = "https://cprs.patentstar.com.cn"


class CPRSClient:
    def __init__(self, username: str = "", password: str = "", base_url: str = CPRS_BASE) -> None:
        self.username = username
        self.password = password
        self.base_url = base_url.rstrip("/") or CPRS_BASE
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest"})

    def login(self) -> None:
        if not self.username or not self.password:
            raise RuntimeError("请先配置 CPRS 账号密码。")
        response = self.session.post(
            f"{self.base_url}/Account/UserLogin",
            data={"loginname": self.username, "password": self.password},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        if data.get("Ret") != 200:
            raise RuntimeError("CPRS 登录失败，请检查账号密码或验证码状态。")

    def search(self, query: str, row_count: int = 20) -> list[PatentCandidate]:
        filter_json = json.dumps({"CO": "", "PT": "", "LG": ""}, ensure_ascii=False)
        response = self.session.post(
            f"{self.base_url}/Search/SearchByQuery",
            data={
                "CurrentQuery": query if query.startswith("F ") else f"F XX {query}",
                "OrderBy": "AD",
                "OrderByType": "DESC",
                "PageNum": "1",
                "DBType": "CN",
                "RowCount": str(row_count),
                "Filter": filter_json,
                "SecSearch": "",
                "IdList": "",
            },
            timeout=90,
        )
        response.raise_for_status()
        data = response.json()
        if data.get("Ret") != 200:
            raise RuntimeError("CPRS 检索失败，可能需要重新登录。")
        rows = (data.get("Data") or {}).get("List") or []
        return [self._row_to_candidate(row) for row in rows]

    def _row_to_candidate(self, row: dict) -> PatentCandidate:
        ipcs = _split_ipcs(row.get("IC") or row.get("IPC") or row.get("IPC_MAIN") or "")
        main_ipc = ipcs[0] if ipcs else ""
        patent_type = str(row.get("PT") or row.get("PatentType") or "发明")
        return PatentCandidate(
            title=_clean(row.get("TI")),
            publication_no=_clean(row.get("PN") or row.get("GN")),
            abstract=_clean(row.get("AB") or row.get("ABS")),
            main_ipc=main_ipc,
            ipcs=ipcs,
            patent_type=patent_type,
            source="CPRS",
            applicant=_clean(row.get("PA")),
            application_no=_clean(row.get("AN")),
            publication_date=_clean(row.get("PD")),
        )


def _split_ipcs(value: str) -> list[str]:
    result: list[str] = []
    for part in str(value or "").replace("；", ";").replace("，", ";").replace(",", ";").split(";"):
        item = part.strip().upper().replace(" ", "")
        if item and item not in result:
            result.append(item)
    return result


def _clean(value) -> str:
    return " ".join(str(value or "").split())
