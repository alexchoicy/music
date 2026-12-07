export function PageHeader({ title }: { title: string }) {
	return (
		<h1 className="text-3xl font-bold tracking-tight lg:text-4xl">{title}</h1>
	);
}
