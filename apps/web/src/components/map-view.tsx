"use client";

import "@xyflow/react/dist/base.css";
import { useQuery } from "@tanstack/react-query";
import {
  Controls,
  type Edge,
  Handle,
  MarkerType,
  type Node,
  type NodeProps,
  Position,
  ReactFlow,
} from "@xyflow/react";
import ELK, { type ElkNode } from "elkjs/lib/elk-api";
import { type Atlas, type Place, Refused, read } from "@/api/client";
import { kindWord, nameOf } from "./kinds";
import { Notice } from "./notice";
import { Queries } from "./queries";
import { StateMark } from "./state-mark";

const INTERNET = "internet";
const WIDE = { width: 236, height: 78 };

type Card = Node<{ place: Place | null; onPath: boolean; chosen: boolean }, "place">;
type Area = Node<{ place: Place; chosen: boolean }, "network">;

function said({ holds, open }: Place) {
  if (!holds && !open) return "no checks";
  return open ? `${open} of ${holds + open} open` : `${holds} ${holds === 1 ? "check holds" : "checks hold"}`;
}

function State({ place }: { place: Place }) {
  return (
    <span className="flex items-center gap-1.5 text-muted">
      {place.holds + place.open > 0 && <StateMark state={place.open ? "open" : "holds"} />}
      {said(place)}
    </span>
  );
}

function PlaceCard({ data, sourcePosition, targetPosition }: NodeProps<Card>) {
  const { place, onPath, chosen } = data;
  const line = onPath || chosen ? "border-text" : "border-rule";
  return (
    <div
      className={`dense flex h-full flex-col justify-center rounded border bg-body px-4 text-small ${line} ${onPath ? "border-2" : ""}`}
    >
      <Handle type="target" position={targetPosition ?? Position.Left} className="invisible" />
      {place ? (
        <>
          <span className="truncate font-semibold">{nameOf(place.address)}</span>
          <span className="flex justify-between gap-2">
            <span className="truncate text-muted">{kindWord(place.kind)}</span>
            <State place={place} />
          </span>
        </>
      ) : (
        <span className="font-semibold">The internet</span>
      )}
      <Handle type="source" position={sourcePosition ?? Position.Right} className="invisible" />
    </div>
  );
}

function NetworkArea({ data: { place, chosen } }: NodeProps<Area>) {
  return (
    <div
      className={`dense h-full rounded border bg-raised/40 text-small ${chosen ? "border-text" : "border-rule"}`}
    >
      <p className="flex justify-between gap-3 px-4 pt-3">
        <span>
          <span className="font-semibold">{nameOf(place.address)}</span>{" "}
          <span className="text-muted">{kindWord(place.kind)}</span>
        </span>
        <State place={place} />
      </p>
    </div>
  );
}

const nodeTypes = { place: PlaceCard, network: NetworkArea };

const elk = new ELK({
  workerFactory: () => new Worker(new URL("elkjs/lib/elk-worker.min.js", import.meta.url)),
});

const spacing = {
  "elk.algorithm": "layered",
  "elk.aspectRatio": "1.8",
  "elk.layered.spacing.nodeNodeBetweenLayers": "120",
  "elk.spacing.nodeNode": "28",
  "elk.edgeLabels.inline": "true",
};

async function layout(atlas: Atlas, down: boolean): Promise<Map<string, ElkNode>> {
  const networks = atlas.places.filter((place) =>
    atlas.places.some((item) => item.network === place.address),
  );
  const inside = (network: string | null) =>
    atlas.places
      .filter((place) => !networks.includes(place) && (place.network ?? null) === network)
      .map((place) => ({ id: place.address, ...WIDE }));
  const outside = atlas.ways.some((way) => way.source === INTERNET);
  const drawn = await elk.layout({
    id: "stack",
    layoutOptions: {
      ...spacing,
      "elk.direction": down ? "DOWN" : "RIGHT",
      ...(networks.length ? { "elk.hierarchyHandling": "INCLUDE_CHILDREN" } : {}),
    },
    children: [
      ...(outside ? [{ id: INTERNET, width: 130, height: 48 }] : []),
      ...networks.map((place) => ({
        id: place.address,
        layoutOptions: { "elk.padding": "[top=52,left=20,bottom=20,right=20]" },
        children: inside(place.address),
      })),
      ...inside(null),
    ],
    edges: atlas.ways.map((way) => ({
      id: `${way.source}>${way.target}`,
      sources: [way.source],
      targets: [way.target],
      labels: [{ text: way.says, width: way.says.length * 7.5, height: 20 }],
    })),
  });
  const found = new Map<string, ElkNode>();
  const collect = (node: ElkNode) => {
    found.set(node.id, node);
    node.children?.forEach(collect);
  };
  collect(drawn);
  return found;
}

function drawing(atlas: Atlas, places: Map<string, ElkNode>, chosen: string | null, down: boolean) {
  const steps = new Set(
    atlas.exposed.flatMap((route) => route.slice(1).map((to, at) => `${route[at]}>${to}`)),
  );
  const onPath = new Set(atlas.exposed.flat());
  const box = (id: string) => {
    const { x = 0, y = 0, width = 0, height = 0 } = places.get(id) ?? {};
    return { position: { x, y }, width, height, style: { width, height } };
  };
  const domAttributes = { "aria-hidden": true };
  const cards = atlas.places.map((place): Card | Area => {
    const lit = chosen === place.address || place.parts?.includes(chosen ?? "") === true;
    const area = (places.get(place.address)?.children?.length ?? 0) > 0;
    const common = { id: place.address, ...box(place.address) };
    if (area) return { ...common, type: "network", data: { place, chosen: lit } };
    const parent = place.network ? { parentId: place.network } : {};
    return {
      ...common,
      ...parent,
      type: "place",
      data: { place, chosen: lit, onPath: onPath.has(place.address) },
    };
  });
  const internet: Card = {
    id: INTERNET,
    ...box(INTERNET),
    type: "place",
    data: { place: null, onPath: onPath.has(INTERNET), chosen: false },
  };
  const edges = atlas.ways.map((way): Edge => {
    const lit = steps.has(`${way.source}>${way.target}`);
    const colour = lit ? "var(--text)" : "var(--muted)";
    return {
      id: `${way.source}>${way.target}`,
      source: way.source,
      target: way.target,
      label: way.says,
      type: "smoothstep",
      zIndex: 2,
      domAttributes,
      markerEnd: { type: MarkerType.ArrowClosed, color: colour },
      style: {
        stroke: colour,
        strokeWidth: lit ? 2.5 : 1.25,
        strokeDasharray: way.kind === "key" ? "4 4" : undefined,
      },
      labelStyle: { fill: "var(--text)", fontSize: 13 },
      labelBgStyle: { fill: "var(--body-deep)" },
      labelBgPadding: [6, 3],
    };
  });
  const nodes = places.has(INTERNET) ? [internet, ...cards] : cards;
  nodes.sort((one, other) => Number(other.type === "network") - Number(one.type === "network"));
  const [from, to] = down ? [Position.Bottom, Position.Top] : [Position.Right, Position.Left];
  return {
    nodes: nodes.map((node) => ({ ...node, domAttributes, sourcePosition: from, targetPosition: to })),
    edges,
  };
}

const told = (address: string) => (address === INTERNET ? "The internet" : nameOf(address));

function Routes({ atlas }: { atlas: Atlas }) {
  const says = (from: string, to: string) =>
    atlas.ways.find((way) => way.source === from && way.target === to)?.says;
  if (!atlas.exposed.length)
    return (
      <p className="font-semibold">
        {atlas.unread.length
          ? "Pulli found no way from the internet to stored data, but it cannot read the whole stack"
          : "No way leads from the internet to stored data"}
      </p>
    );
  return (
    <>
      <p className="font-semibold">
        {atlas.exposed.length === 1
          ? "One way leads from the internet to stored data"
          : `${atlas.exposed.length} ways lead from the internet to stored data`}
      </p>
      <ol className="mt-1 text-small">
        {atlas.exposed.map((route) => (
          <li key={route.join()}>
            {route.map((address, at) => (
              <span key={address}>
                {at > 0 && <span className="text-muted">, {says(route[at - 1] ?? "", address)}, </span>}
                {told(address)}
              </span>
            ))}
          </li>
        ))}
      </ol>
    </>
  );
}

function Ajar({ atlas }: { atlas: Atlas }) {
  return atlas.ajar.map((way) => (
    <p key={way.target} className="mt-3 max-w-prose text-small">
      The firewall of {nameOf(way.target)} lets the whole internet in on {way.says}. Nothing leads there now,
      but that firewall would stop nobody.
    </p>
  ));
}

function Unread({ atlas }: { atlas: Atlas }) {
  if (!atlas.unread.length) return null;
  const more = atlas.unread.length - 4;
  const names = [...atlas.unread.slice(0, 4).map(nameOf), ...(more > 0 ? [`${more} more`] : [])];
  return (
    <p className="mt-3 max-w-prose text-small">
      Pulli does not know who reaches {new Intl.ListFormat("en").format(names)}, or what
      {atlas.unread.length === 1 ? " it " : " they "}
      can open.
    </p>
  );
}

function Everything({ atlas }: { atlas: Atlas }) {
  return (
    <ul className="sr-only" aria-label="Everything on the map">
      {atlas.places.map((place) => (
        <li key={place.address}>
          {nameOf(place.address)}, {kindWord(place.kind)}, {said(place)}
        </li>
      ))}
      {atlas.ways.map((way) => (
        <li key={`${way.source}>${way.target}`}>
          {told(way.source)} to {told(way.target)}: {way.says}
        </li>
      ))}
    </ul>
  );
}

type Props = { home: string; round: number; chosen: string | null; onChoose: (address: string) => void };

function Drawn({ home, round, chosen, onChoose }: Props) {
  const down = matchMedia("(max-width: 899px)").matches;
  const found = useQuery({
    queryKey: ["map", home, round, down],
    staleTime: Number.POSITIVE_INFINITY,
    queryFn: async () => {
      const atlas = await read<Atlas>(`${home}/map/${round}`);
      return { atlas, places: await layout(atlas, down) };
    },
  });
  if (found.error)
    return (
      <div className="px-5 py-6 sm:px-8 wide:px-14">
        <Notice title={found.error.message}>
          {found.error instanceof Refused ? found.error.refusal.next_step : "Try again in a moment."}
        </Notice>
      </div>
    );
  if (!found.data) return <p className="px-5 py-6 text-muted sm:px-8 wide:px-14">Drawing the map</p>;
  const { atlas, places } = found.data;
  const { width = 1, height = 1 } = places.get("stack") ?? {};
  return (
    <>
      <div className="px-5 pt-5 sm:px-8 wide:px-14">
        <Routes atlas={atlas} />
        <Ajar atlas={atlas} />
        <Unread atlas={atlas} />
      </div>
      <Everything atlas={atlas} />
      <div
        className="w-full"
        style={{ height: `clamp(320px, ${Math.round((height / width) * 100)}cqw, 72vh)` }}
      >
        <ReactFlow
          className="map"
          {...drawing(atlas, places, chosen, down)}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: { x: "24px", y: "24px", right: "60px" }, maxZoom: 1 }}
          minZoom={0.2}
          nodesDraggable={false}
          nodesConnectable={false}
          nodesFocusable={false}
          edgesFocusable={false}
          zoomOnScroll={false}
          preventScrolling={false}
          onNodeClick={(_, node) => node.id !== INTERNET && onChoose(node.id)}
        >
          <Controls showInteractive={false} position="top-right" />
        </ReactFlow>
      </div>
    </>
  );
}

export default function MapView(props: Props) {
  return (
    <Queries>
      <div className="@container">
        <Drawn {...props} />
      </div>
    </Queries>
  );
}
