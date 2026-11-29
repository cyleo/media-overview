"use client";

import { useState } from "react";
import { MediaCard, MediaItemProps } from "./MediaCard";
import { ItemModal } from "./ItemModal";

interface MediaGridProps {
    items: MediaItemProps[];
    /** Called after an item was edited or deleted in its modal. */
    onChanged?: () => void;
}

export function MediaGrid({ items, onChanged }: MediaGridProps) {
    const [selectedItem, setSelectedItem] = useState<MediaItemProps | null>(null);

    return (
        <>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-4 md:gap-6">
                {items.map((item) => (
                    <MediaCard
                        key={item.id}
                        item={item}
                        onClick={setSelectedItem}
                    />
                ))}
            </div>

            <ItemModal
                item={selectedItem}
                isOpen={!!selectedItem}
                onClose={() => setSelectedItem(null)}
                onChanged={onChanged}
            />
        </>
    );
}
