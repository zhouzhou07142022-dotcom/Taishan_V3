import '../styles/main.css';
import {
  PROJECT_CONFIG,
  MODULES
} from './core/config.js';

const app = document.querySelector('#app');

const moduleCards = MODULES.map(module => `
  <article class="module-card module-${module.id}">
    <div class="module-meta">
      <span>${module.englishName}</span>
      <span class="member">${module.member}</span>
    </div>
    <h2>${module.title}</h2>
    <p>${module.description}</p>
    <div class="module-status">
      <span class="status-dot"></span>
      Awaiting integration
    </div>
  </article>
`).join('');

app.innerHTML = `
  <header class="header">
    <div class="header-inner">
      <div class="brand">
        <div class="seal">泰</div>
        <div>
          <div class="brand-name">${PROJECT_CONFIG.name}</div>
          <div class="brand-en">
            ${PROJECT_CONFIG.englishName}
          </div>
        </div>
      </div>
      <span class="version">
        V3 / ${PROJECT_CONFIG.stage}
      </span>
    </div>
  </header>

  <main class="container">
    <section class="hero">
      <div class="eyebrow">
        DIGITAL CULTURAL HERITAGE / 01
      </div>
      <h1>山岳之间，石刻千年。</h1>
      <p>
        在自然地形与历史遗存之间，
        探索泰山的文化印记。
      </p>
    </section>

    <section class="section-heading">
      <h2>项目开发模块</h2>
      <span>PROJECT MODULES</span>
    </section>

    <section class="module-grid">
      ${moduleCards}
    </section>

    <section class="workspace">
      <span class="eyebrow">SPATIAL EXPLORATION</span>
      <h2>Geospatial Workspace</h2>
      <p>等待正式空间资源接入</p>
      <span class="workspace-note">
        当前为D9工程初始化版本，尚未加载地图及碑刻数据。
      </span>
    </section>

    <section class="system-status">
      <span class="ready">
        <span class="ready-dot"></span>
        Application ready
      </span>
      <span>Version ${PROJECT_CONFIG.version}</span>
    </section>
  </main>

  <footer class="footer">
    <span>TAISHAN PROJECT · ${PROJECT_CONFIG.stage}</span>
    <span>${PROJECT_CONFIG.edition}</span>
  </footer>
`;

console.info('[Taishan V3] Application initialized');
console.table(PROJECT_CONFIG);
