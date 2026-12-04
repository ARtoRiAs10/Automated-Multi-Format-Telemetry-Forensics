import ReplayClient from "@/components/ReplayClient";

export default function ReplayPage({ params }: { params: { id: string } }) {
  return <ReplayClient logId={params.id} />;
}