export const PROJECT_CONFIG = Object.freeze({
  name: '石刻千年 · 泰山印记',
  englishName: 'TAISHAN CULTURAL EXPLORER',
  version: '0.1.0',
  stage: 'D9',
  edition: 'Development Edition',
  dataMode: 'pending'
});

export const MODULES = Object.freeze([
  {
    id: 'culture',
    member: 'A',
    title: '文化探索',
    englishName: 'Culture',
    description: '历史时间轴、碑刻档案、拓片与文化兴趣',
    status: 'pending'
  },
  {
    id: 'spatial',
    member: 'B',
    title: '地理空间',
    englishName: 'Terrain',
    description: '真实三维地形、高程、坡度与空间分析',
    status: 'pending'
  },
  {
    id: 'visualization',
    member: 'C',
    title: '交互可视化',
    englishName: 'Visualization',
    description: '二维三维地图、统计图表与交互联动',
    status: 'pending'
  }
]);
