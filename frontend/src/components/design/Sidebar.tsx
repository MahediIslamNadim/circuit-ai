import React from 'react';
import styles from '../../pages/design.module.css';

interface SidebarProps {
  onAction: (action: string) => void;
  activeTab: string;
}

interface Item { icon: string; label: string; action: string }

const SECTIONS: { id: string; title: string; items: Item[] }[] = [
  { id: 'workspace', title: 'Workspace', items: [
    { icon: '⚡', label: 'New Design', action: 'new' },
    { icon: '📁', label: 'My Projects', action: 'projects' },
    { icon: '🕐', label: 'Recent', action: 'projects' },
    { icon: '⭐', label: 'Templates', action: 'templates' },
  ]},
  { id: 'design', title: 'Design', items: [
    { icon: '📐', label: 'Schematic', action: 'tab:schematic' },
    { icon: '🔲', label: 'PCB Layout', action: 'tab:pcb' },
    { icon: '📦', label: '3D Preview', action: 'tab:pcb3d' },
    { icon: '⚡', label: 'Wiring', action: 'tab:wiring' },
    { icon: '📈', label: 'Simulation', action: 'tab:sim' },
    { icon: '💻', label: 'Firmware', action: 'tab:firmware' },
    { icon: '🧪', label: 'HIL Test', action: 'tab:hil' },
    { icon: '📋', label: 'BOM', action: 'tab:bom' },
  ]},
  { id: 'library', title: 'Library', items: [
    { icon: '🔍', label: 'Fetch Component', action: 'fetch' },
    { icon: '🔧', label: 'Components', action: 'fetch' },
    { icon: '📡', label: 'Sensors', action: 'fetch' },
    { icon: '🔌', label: 'Connectors', action: 'fetch' },
    { icon: '⚙️', label: 'Power', action: 'fetch' },
  ]},
  { id: 'analysis', title: 'Analysis', items: [
    { icon: '📊', label: 'SPICE Sim', action: 'soon' },
    { icon: '✅', label: 'ERC Check', action: 'bottom:erc' },
    { icon: '🔍', label: 'Signal Integrity', action: 'soon' },
  ]},
  { id: 'export', title: 'Export', items: [
    { icon: '📤', label: 'KiCad', action: 'export:kicad' },
    { icon: '🏭', label: 'Gerber', action: 'soon' },
    { icon: '📄', label: 'SVG', action: 'export:schematic_svg' },
    { icon: '📊', label: 'BOM CSV', action: 'export:bom_csv' },
  ]},
];

export default function Sidebar({ onAction, activeTab }: SidebarProps) {
  return (
    <div className={styles.sidebar}>
      <div className={styles.sidebarLogo}>
        <div className={styles.sidebarLogoIcon}>C</div>
        <div>
          <div className={styles.sidebarLogoText}>Circuit AI</div>
          <div className={styles.sidebarLogoSub}>AI Hardware Engineer</div>
        </div>
      </div>

      <div className={styles.sidebarSections}>
        {SECTIONS.map((section) => (
          <div key={section.id} className={styles.sidebarSection}>
            <div className={styles.sidebarSectionTitle}>{section.title}</div>
            {section.items.map((item) => {
              const active = item.action === `tab:${activeTab}` || (item.action === 'tab:pcb3d' && activeTab === 'pcb');
              return (
                <div
                  key={item.label}
                  className={active ? `${styles.sidebarItem} ${styles.sidebarItemActive}` : `${styles.sidebarItem} ${styles.sidebarItemInactive}`}
                  onClick={() => onAction(item.action)}
                >
                  <span className={styles.sidebarItemIcon}>{item.icon}</span>
                  <span>{item.label}</span>
                </div>
              );
            })}
          </div>
        ))}
      </div>

      <div className={styles.sidebarUser}>
        <div className={styles.sidebarUserCard}>
          <div className={styles.sidebarUserAvatar}>N</div>
          <div>
            <div className={styles.sidebarUserName}>Nadim</div>
            <div className={styles.sidebarUserPlan}>Pro Plan</div>
          </div>
        </div>
      </div>
    </div>
  );
}
