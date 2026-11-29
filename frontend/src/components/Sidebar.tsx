"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useLang, useT, setLang, LANGS } from "@/lib/i18n";
import { LayoutDashboard, ChartPie, Settings, Menu, X, PlusCircle, Plus } from "lucide-react";
import { clsx } from "clsx";
import { motion, AnimatePresence } from "framer-motion";
import { CameraUpload } from "./CameraUpload";
import { CATEGORIES } from "@/lib/media";
import { useSettingsStore } from "@/store/settingsStore";

const NAV_ITEMS = [
    { key: "dashboard", href: "/", icon: LayoutDashboard },
    { key: "insights", href: "/insights", icon: ChartPie },
    ...CATEGORIES.map((c) => ({ key: c.slug, href: `/category/${c.slug}`, icon: c.icon })),
    { key: "settings", href: "/settings", icon: Settings },
];

export function Sidebar() {
    const pathname = usePathname();
    const t = useT("shell");
    const c = useT("common");
    const lang = useLang();
    const [isOpen, setIsOpen] = useState(false);
    const [isCameraOpen, setIsCameraOpen] = useState(false);

    // The Sidebar is on every page: load the app-wide settings (currency) and locations once here.
    useEffect(() => {
        const { fetchSettings, fetchLocations } = useSettingsStore.getState();
        fetchSettings();
        fetchLocations();
    }, []);

    useEffect(() => {
        document.documentElement.lang = lang;
    }, [lang]);

    const navLabel = (key: string) =>
        key === "dashboard" || key === "insights" || key === "settings" ? t.nav[key] : c.categories[key]?.label ?? key;

    const brand = (
        <Link href="/" onClick={() => setIsOpen(false)} className="flex items-center gap-2.5 font-bold tracking-tight">
            <Image src="/logo.svg" alt="" width={32} height={32} className="w-8 h-8 rounded-lg" />
            <span>Media Overview</span>
        </Link>
    );

    const sidebarContent = (
        <div className="flex flex-col h-full glass-panel md:border-r border-r-0 md:border-b-0 border-b">
            <div className="p-6">
                <div className="text-xl">{brand}</div>
            </div>

            <nav className="flex-1 px-4 space-y-1 overflow-y-auto">
                {NAV_ITEMS.map((item) => {
                    const Icon = item.icon;
                    const isActive = pathname === item.href;

                    return (
                        <Link
                            key={item.href}
                            href={item.href}
                            onClick={() => setIsOpen(false)}
                            className={clsx(
                                "flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all duration-200 font-medium text-sm",
                                isActive
                                    ? "bg-primary text-primary-foreground shadow-sm"
                                    : "text-foreground/80 hover:bg-foreground/5 hover:text-foreground"
                            )}
                        >
                            <Icon className="w-5 h-5" />
                            {navLabel(item.key)}
                        </Link>
                    );
                })}
            </nav>

            <div className="p-4 flex flex-col gap-3">
                <div role="group" aria-label={c.language} className="flex rounded-xl bg-foreground/5 p-1 text-xs font-bold">
                    {LANGS.map((l) => (
                        <button
                            key={l}
                            type="button"
                            onClick={() => setLang(l)}
                            aria-pressed={lang === l}
                            className={clsx(
                                "flex-1 py-1.5 rounded-lg transition-colors",
                                lang === l ? "bg-background shadow-sm text-foreground" : "text-foreground/60 hover:text-foreground"
                            )}
                        >
                            {l.toUpperCase()}
                        </button>
                    ))}
                </div>
                <button onClick={() => setIsCameraOpen(true)} className="w-full flex items-center justify-center gap-2 bg-foreground/5 hover:bg-foreground/10 text-foreground py-3 rounded-xl transition-colors font-medium">
                    <PlusCircle className="w-5 h-5" />
                    <span>{t.snapAdd}</span>
                </button>
            </div>
        </div>
    );

    return (
        <>
            <CameraUpload isOpen={isCameraOpen} onClose={() => setIsCameraOpen(false)} />
            {/* Mobile Header & Toggle */}
            <div className="md:hidden fixed top-0 left-0 right-0 z-50 glass-panel flex items-center justify-between p-4">
                <div className="text-lg">{brand}</div>
                <button onClick={() => setIsOpen(true)} aria-label={t.openMenu} className="p-2 -mr-2 text-foreground">
                    <Menu className="w-6 h-6" />
                </button>
            </div>

            {/* Mobile add button (Material-style FAB), the drawer's snap button is too far away */}
            {!isOpen && !isCameraOpen && (
                <button
                    onClick={() => setIsCameraOpen(true)}
                    aria-label={t.addItem}
                    className="md:hidden fixed right-5 z-40 w-14 h-14 rounded-2xl bg-primary text-primary-foreground shadow-lg shadow-primary/30 flex items-center justify-center active:scale-95 transition-transform"
                    style={{ bottom: "calc(1.5rem + env(safe-area-inset-bottom))" }}
                >
                    <Plus className="w-7 h-7" />
                </button>
            )}

            {/* Desktop Sidebar */}
            <aside className="hidden md:flex flex-col w-[260px] flex-shrink-0 h-dvh z-10 relative">
                {sidebarContent}
            </aside>

            {/* Mobile Sidebar Overlay */}
            <AnimatePresence>
                {isOpen && (
                    <>
                        <motion.div
                            initial={{ opacity: 0 }}
                            animate={{ opacity: 1 }}
                            exit={{ opacity: 0 }}
                            onClick={() => setIsOpen(false)}
                            className="md:hidden fixed inset-0 bg-black/40 backdrop-blur-sm z-40"
                        />
                        <motion.aside
                            initial={{ x: "-100%" }}
                            animate={{ x: 0 }}
                            exit={{ x: "-100%" }}
                            transition={{ type: "spring", damping: 25, stiffness: 200 }}
                            className="md:hidden fixed inset-y-0 left-0 w-[280px] z-50"
                        >
                            <button
                                onClick={() => setIsOpen(false)}
                                aria-label={t.closeMenu}
                                className="absolute top-4 right-4 p-2 text-foreground/80 hover:text-foreground z-50"
                            >
                                <X className="w-6 h-6" />
                            </button>
                            {sidebarContent}
                        </motion.aside>
                    </>
                )}
            </AnimatePresence>
        </>
    );
}
