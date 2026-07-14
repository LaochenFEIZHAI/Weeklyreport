export type Category =
  | '打印机故障与维护'
  | '电脑硬件维修'
  | '网络故障'
  | '软件与系统故障'
  | '设备调配与厂商质保'

export interface Ticket {
  id: number
  week: string
  date: string
  dept: string
  area: string
  category: Category
  desc: string
}

export const categories: Category[] = [
  '打印机故障与维护',
  '电脑硬件维修',
  '网络故障',
  '软件与系统故障',
  '设备调配与厂商质保',
]

export const categoryColors: Record<Category, string> = {
  打印机故障与维护: '#3b82f6',
  电脑硬件维修: '#10b981',
  网络故障: '#06b6d4',
  软件与系统故障: '#f59e0b',
  设备调配与厂商质保: '#ef4444',
}

export const dates = ['6.29', '6.30', '7.1', '7.2', '7.3']

// area 为 '—' 表示周报未细分到具体区域
// week 为 ISO 周次 key，如 2026-W27
const W27 = '2026-W27'
export const tickets: Ticket[] = [
  { id: 1, week: W27, date: '6.29', dept: '骨一科', area: '—', category: '打印机故障与维护', desc: '共享打印机打印不了，删除驱动重新配置共享' },
  { id: 2, week: W27, date: '6.29', dept: '门诊', area: '分诊处', category: '打印机故障与维护', desc: '打印机未设默认，设置默认后修复' },
  { id: 3, week: W27, date: '6.29', dept: '政治处', area: '—', category: '设备调配与厂商质保', desc: '借用国产电脑给为军服务办备用，原电脑送厂家质保' },
  { id: 4, week: W27, date: '6.30', dept: '体检中心', area: '—', category: '打印机故障与维护', desc: '惠普双面打印机打印服务自动停止，与软件科沟通排查' },
  { id: 5, week: W27, date: '6.30', dept: '文印室', area: '—', category: '打印机故障与维护', desc: '奔图大复印机卡纸，天气潮湿致A4纸湿软，换新纸解决' },
  { id: 6, week: W27, date: '6.30', dept: '文印室', area: '—', category: '设备调配与厂商质保', desc: '联想大复印机输稿轮断裂，联系厂家上门更换' },
  { id: 7, week: W27, date: '6.30', dept: '体检中心', area: '—', category: '打印机故障与维护', desc: '不能双面打印，双面打印功能未勾选' },
  { id: 8, week: W27, date: '6.30', dept: '烧伤科', area: '医生站', category: '打印机故障与维护', desc: '医生站打印机产生规则黑点，硒鼓架问题，更换后解决' },
  { id: 9, week: W27, date: '6.30', dept: '骨三科', area: '—', category: '软件与系统故障', desc: '软件无法启动，文件默认打开方式被excel覆盖，删除注册表后恢复' },
  { id: 10, week: W27, date: '6.30', dept: '骨三科', area: '—', category: '打印机故障与维护', desc: '彩色奔图打印机打印异常，粉墨用完，改黑白打印模式及驱动' },
  { id: 11, week: W27, date: '6.30', dept: '骨三科', area: '主任办公室', category: '软件与系统故障', desc: '主任办公室et文件打不开，安装WPS后正常' },
  { id: 12, week: W27, date: '7.1', dept: '政治处', area: '5楼第二组', category: '打印机故障与维护', desc: '5楼第二组打印机打印不出，共享打印器坏，更换后正常' },
  { id: 13, week: W27, date: '7.1', dept: '影像科', area: 'CT1室', category: '打印机故障与维护', desc: 'CT1室打印机闪红灯，卡纸，取出卡纸后正常' },
  { id: 14, week: W27, date: '7.1', dept: '检验科', area: '4楼自助报告', category: '打印机故障与维护', desc: '4楼自助报告打印机卡纸，进纸盘内纸摆放不整齐导致' },
  { id: 15, week: W27, date: '7.1', dept: '体检中心', area: '—', category: '软件与系统故障', desc: '体检管理平台打印不出，测试页正常，排除硬件后移交软件组' },
  { id: 16, week: W27, date: '7.1', dept: '骨四科', area: '—', category: '打印机故障与维护', desc: '打印产生规则黑点，清理硒鼓架后改善，建议更换' },
  { id: 17, week: W27, date: '7.1', dept: '体检中心', area: '—', category: '打印机故障与维护', desc: '标签打印机卡纸，拆机取纸后恢复' },
  { id: 18, week: W27, date: '7.1', dept: '骨一科', area: '—', category: '打印机故障与维护', desc: '标签打印机打印内容缺失，重启后正常' },
  { id: 19, week: W27, date: '7.1', dept: '骨四科', area: '—', category: '打印机故障与维护', desc: 'LJ2205打印有黑边，硒鼓架清洁后正常' },
  { id: 20, week: W27, date: '7.2', dept: '护理部', area: '5楼', category: '设备调配与厂商质保', desc: '5楼电脑移装，原位置电脑拆除' },
  { id: 21, week: W27, date: '7.2', dept: '深蓝书吧', area: '—', category: '打印机故障与维护', desc: '奔图打印机打印效果不好，黑色硒鼓不足' },
  { id: 22, week: W27, date: '7.2', dept: '体检中心', area: '—', category: '打印机故障与维护', desc: '奔图打印机出纸撕裂，拿回科室维修，调用备用打印机' },
  { id: 23, week: W27, date: '7.2', dept: '体检中心', area: '—', category: '打印机故障与维护', desc: '打印机不能打印，电源脱落' },
  { id: 24, week: W27, date: '7.2', dept: '质控科', area: '—', category: '电脑硬件维修', desc: '安装老电脑，显示器底座断裂，换新显示器' },
  { id: 25, week: W27, date: '7.2', dept: '骨三科', area: '—', category: '电脑硬件维修', desc: '显示器偏色，更换VGA线后正常' },
  { id: 26, week: W27, date: '7.2', dept: '骨三科', area: '护士站', category: '电脑硬件维修', desc: '护士站电脑不启动，H81主板供电问题，拿回科室维修' },
  { id: 27, week: W27, date: '7.3', dept: '骨三科', area: '护士站', category: '电脑硬件维修', desc: '修主板：排查晶振/BIOS，加固电解电容，CMOS放电，底座接触调整' },
  { id: 28, week: W27, date: '7.3', dept: 'ICU', area: '—', category: '打印机故障与维护', desc: '手腕带打印机打印不了，USB口接触不好，换口后正常' },
  { id: 29, week: W27, date: '7.3', dept: '病案室', area: '—', category: '打印机故障与维护', desc: '复印机复印一半断电，开机后取出卡纸正常' },
  { id: 30, week: W27, date: '7.3', dept: '骨三科', area: '护士站', category: '电脑硬件维修', desc: '主板维修好后送回安装，观察稳定性' },
  { id: 31, week: W27, date: '7.3', dept: '骨三科', area: '工作站', category: '软件与系统故障', desc: '工作站间隔刷新报数据库错误，排除硬件后移交软件组' },
  { id: 32, week: W27, date: '7.3', dept: '体检中心', area: '—', category: '软件与系统故障', desc: '隔天开电脑打印不了，打印服务不自启动，写脚本自动触发解决' },
]
