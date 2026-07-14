# ruff: noqa: E501

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import Category, ImportStatus, Role, RowStatus, WeekVersionStatus
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import ImportBatch, ImportRow, Ticket, User, WeekVersion
from app.scripts.normalize_departments import normalize_department_data
from app.services.snapshots import persist_snapshot
from app.services.week import date_label


DEMO_WEEK_KEY = "2026-W27"

DEMO_TICKETS: tuple[dict[str, object], ...] = (
    {"date": date(2026, 6, 29), "dept": "骨一科", "area": "—", "category": Category.PRINTER, "desc": "共享打印机打印不了，删除驱动重新配置共享"},
    {"date": date(2026, 6, 29), "dept": "门诊", "area": "分诊处", "category": Category.PRINTER, "desc": "打印机未设默认，设置默认后修复"},
    {"date": date(2026, 6, 29), "dept": "政治处", "area": "—", "category": Category.DEVICE, "desc": "借用国产电脑给为军服务办备用，原电脑送厂家质保"},
    {"date": date(2026, 6, 30), "dept": "体检中心", "area": "—", "category": Category.PRINTER, "desc": "惠普双面打印机打印服务自动停止，与软件科沟通排查"},
    {"date": date(2026, 6, 30), "dept": "文印室", "area": "—", "category": Category.PRINTER, "desc": "奔图大复印机卡纸，天气潮湿致A4纸湿软，换新纸解决"},
    {"date": date(2026, 6, 30), "dept": "文印室", "area": "—", "category": Category.DEVICE, "desc": "联想大复印机输稿轮断裂，联系厂家上门更换"},
    {"date": date(2026, 6, 30), "dept": "体检中心", "area": "—", "category": Category.PRINTER, "desc": "不能双面打印，双面打印功能未勾选"},
    {"date": date(2026, 6, 30), "dept": "烧伤科", "area": "医生站", "category": Category.PRINTER, "desc": "医生站打印机产生规则黑点，硒鼓架问题，更换后解决"},
    {"date": date(2026, 6, 30), "dept": "骨三科", "area": "—", "category": Category.SOFTWARE, "desc": "软件无法启动，文件默认打开方式被excel覆盖，删除注册表后恢复"},
    {"date": date(2026, 6, 30), "dept": "骨三科", "area": "—", "category": Category.PRINTER, "desc": "彩色奔图打印机打印异常，粉墨用完，改黑白打印模式及驱动"},
    {"date": date(2026, 6, 30), "dept": "骨三科", "area": "主任办公室", "category": Category.SOFTWARE, "desc": "主任办公室et文件打不开，安装WPS后正常"},
    {"date": date(2026, 7, 1), "dept": "政治处", "area": "5楼第二组", "category": Category.PRINTER, "desc": "5楼第二组打印机打印不出，共享打印器坏，更换后正常"},
    {"date": date(2026, 7, 1), "dept": "影像科", "area": "CT1室", "category": Category.PRINTER, "desc": "CT1室打印机闪红灯，卡纸，取出卡纸后正常"},
    {"date": date(2026, 7, 1), "dept": "检验科", "area": "4楼自助报告", "category": Category.PRINTER, "desc": "4楼自助报告打印机卡纸，进纸盘内纸摆放不整齐导致"},
    {"date": date(2026, 7, 1), "dept": "体检中心", "area": "—", "category": Category.SOFTWARE, "desc": "体检管理平台打印不出，测试页正常，排除硬件后移交软件组"},
    {"date": date(2026, 7, 1), "dept": "骨四科", "area": "—", "category": Category.PRINTER, "desc": "打印产生规则黑点，清理硒鼓架后改善，建议更换"},
    {"date": date(2026, 7, 1), "dept": "体检中心", "area": "—", "category": Category.PRINTER, "desc": "标签打印机卡纸，拆机取纸后恢复"},
    {"date": date(2026, 7, 1), "dept": "骨一科", "area": "—", "category": Category.PRINTER, "desc": "标签打印机打印内容缺失，重启后正常"},
    {"date": date(2026, 7, 1), "dept": "骨四科", "area": "—", "category": Category.PRINTER, "desc": "LJ2205打印有黑边，硒鼓架清洁后正常"},
    {"date": date(2026, 7, 2), "dept": "护理部", "area": "5楼", "category": Category.DEVICE, "desc": "5楼电脑移装，原位置电脑拆除"},
    {"date": date(2026, 7, 2), "dept": "深蓝书吧", "area": "—", "category": Category.PRINTER, "desc": "奔图打印机打印效果不好，黑色硒鼓不足"},
    {"date": date(2026, 7, 2), "dept": "体检中心", "area": "—", "category": Category.PRINTER, "desc": "奔图打印机出纸撕裂，拿回科室维修，调用备用打印机"},
    {"date": date(2026, 7, 2), "dept": "体检中心", "area": "—", "category": Category.PRINTER, "desc": "打印机不能打印，电源脱落"},
    {"date": date(2026, 7, 2), "dept": "质控科", "area": "—", "category": Category.HARDWARE, "desc": "安装老电脑，显示器底座断裂，换新显示器"},
    {"date": date(2026, 7, 2), "dept": "骨三科", "area": "—", "category": Category.HARDWARE, "desc": "显示器偏色，更换VGA线后正常"},
    {"date": date(2026, 7, 2), "dept": "骨三科", "area": "护士站", "category": Category.HARDWARE, "desc": "护士站电脑不启动，H81主板供电问题，拿回科室维修"},
    {"date": date(2026, 7, 3), "dept": "骨三科", "area": "护士站", "category": Category.HARDWARE, "desc": "修主板：排查晶振/BIOS，加固电解电容，CMOS放电，底座接触调整"},
    {"date": date(2026, 7, 3), "dept": "ICU", "area": "—", "category": Category.PRINTER, "desc": "手腕带打印机打印不了，USB口接触不好，换口后正常"},
    {"date": date(2026, 7, 3), "dept": "病案室", "area": "—", "category": Category.PRINTER, "desc": "复印机复印一半断电，开机后取出卡纸正常"},
    {"date": date(2026, 7, 3), "dept": "骨三科", "area": "护士站", "category": Category.HARDWARE, "desc": "主板维修好后送回安装，观察稳定性"},
    {"date": date(2026, 7, 3), "dept": "骨三科", "area": "工作站", "category": Category.SOFTWARE, "desc": "工作站间隔刷新报数据库错误，排除硬件后移交软件组"},
    {"date": date(2026, 7, 3), "dept": "体检中心", "area": "—", "category": Category.SOFTWARE, "desc": "隔天开电脑打印不了，打印服务不自启动，写脚本自动触发解决"},
)


def ensure_admin(db: Session) -> User:
    settings = get_settings()
    user = db.scalar(select(User).where(User.username == settings.admin_username))
    if user:
        if user.role != Role.ADMIN or not user.is_active:
            user.role = Role.ADMIN
            user.is_active = True
        return user

    user = User(
        username=settings.admin_username,
        password_hash=hash_password(settings.admin_password),
        role=Role.ADMIN,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def seed_demo_week(db: Session, admin: User) -> WeekVersion:
    existing = db.scalar(
        select(WeekVersion).where(
            WeekVersion.week_key == DEMO_WEEK_KEY,
            WeekVersion.status == WeekVersionStatus.ACTIVE,
        )
    )
    if existing:
        return existing

    now = datetime.now(UTC)
    batch = ImportBatch(
        filename="seed-2026-W27.xlsx",
        file_sha256="seed-demo-2026-W27",
        status=ImportStatus.PUBLISHED,
        week_key=DEMO_WEEK_KEY,
        total_rows=len(DEMO_TICKETS),
        error_count=0,
        uploaded_by_id=admin.id,
        published_by_id=admin.id,
        published_at=now,
    )
    db.add(batch)
    db.flush()

    version_no = (
        db.scalar(select(WeekVersion.version_no).where(WeekVersion.week_key == DEMO_WEEK_KEY).order_by(WeekVersion.version_no.desc()).limit(1))
        or 0
    ) + 1
    version = WeekVersion(
        week_key=DEMO_WEEK_KEY,
        version_no=version_no,
        status=WeekVersionStatus.ACTIVE,
        batch_id=batch.id,
        ticket_count=len(DEMO_TICKETS),
        published_by_id=admin.id,
        published_at=now,
    )
    db.add(version)
    db.flush()

    for index, item in enumerate(DEMO_TICKETS, start=1):
        ticket_date = item["date"]
        if not isinstance(ticket_date, date):
            raise TypeError("Seed ticket date must be a date")
        category = item["category"]
        if not isinstance(category, Category):
            raise TypeError("Seed ticket category must be a Category")
        source_row_no = index + 1
        db.add(
            ImportRow(
                batch_id=batch.id,
                source_row_no=source_row_no,
                ticket_date=ticket_date,
                week_key=DEMO_WEEK_KEY,
                dept=str(item["dept"]),
                area=str(item["area"]),
                desc=str(item["desc"]),
                model_category=category,
                model_confidence=1.0,
                model_reason="seed",
                final_category=category,
                validation_status=RowStatus.VALID,
                validation_errors=[],
            )
        )
        db.add(
            Ticket(
                week_version_id=version.id,
                source_row_no=source_row_no,
                ticket_date=ticket_date,
                date_label=date_label(ticket_date),
                dept=str(item["dept"]),
                area=str(item["area"]),
                category=category,
                desc=str(item["desc"]),
            )
        )

    db.flush()
    persist_snapshot(db, version)
    return version


def seed_database(db: Session) -> dict[str, object]:
    admin = ensure_admin(db)
    version = seed_demo_week(db, admin)
    normalize_department_data(db)
    return {
        "admin_username": admin.username,
        "demo_week_key": version.week_key,
        "demo_version_no": version.version_no,
        "demo_ticket_count": version.ticket_count,
    }


def main() -> None:
    with SessionLocal() as db:
        result = seed_database(db)
    print(
        "Seed complete: "
        f"admin={result['admin_username']}, "
        f"week={result['demo_week_key']}, "
        f"version={result['demo_version_no']}, "
        f"tickets={result['demo_ticket_count']}"
    )


if __name__ == "__main__":
    main()
