-- Allow authenticated users to persist agent_results, research_reports, and source_documents for their own tasks
CREATE POLICY "agent_results_insert_own" ON public.agent_results
    FOR INSERT WITH CHECK (
        task_id IN (SELECT id FROM public.research_tasks WHERE user_id = auth.uid())
    );

CREATE POLICY "agent_results_update_own" ON public.agent_results
    FOR UPDATE USING (
        task_id IN (SELECT id FROM public.research_tasks WHERE user_id = auth.uid())
    );

CREATE POLICY "reports_insert_own" ON public.research_reports
    FOR INSERT WITH CHECK (
        task_id IN (SELECT id FROM public.research_tasks WHERE user_id = auth.uid())
    );

CREATE POLICY "reports_update_own" ON public.research_reports
    FOR UPDATE USING (
        task_id IN (SELECT id FROM public.research_tasks WHERE user_id = auth.uid())
    );

CREATE POLICY "sources_insert_own" ON public.source_documents
    FOR INSERT WITH CHECK (
        task_id IN (SELECT id FROM public.research_tasks WHERE user_id = auth.uid())
    );
