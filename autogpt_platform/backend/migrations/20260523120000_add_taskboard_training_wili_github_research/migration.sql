-- CreateEnum
CREATE TYPE "TaskBoardTaskType" AS ENUM ('AGENT_TRAINING_UPLOAD', 'GITHUB_REPO_RESEARCH');

-- CreateEnum
CREATE TYPE "TaskBoardTaskStatus" AS ENUM ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED');

-- CreateEnum
CREATE TYPE "AgentTrainingUploadStatus" AS ENUM ('PENDING', 'QUEUED', 'PROCESSING', 'COMPLETED', 'FAILED');

-- CreateEnum
CREATE TYPE "WiliEntrySource" AS ENUM ('GITHUB_REPO', 'AGENT_TRAINING', 'MANUAL');

-- CreateEnum
CREATE TYPE "GitHubResearchJobStatus" AS ENUM ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED', 'CANCELLED');

-- CreateTable
CREATE TABLE "AgentTrainingUpload" (
    "id" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    "userId" TEXT NOT NULL,
    "agentGraphId" TEXT,
    "agentGraphVersion" INTEGER,
    "name" TEXT NOT NULL,
    "description" TEXT,
    "storagePath" TEXT NOT NULL,
    "fileName" TEXT NOT NULL,
    "mimeType" TEXT NOT NULL,
    "sizeBytes" BIGINT NOT NULL,
    "status" "AgentTrainingUploadStatus" NOT NULL DEFAULT 'PENDING',
    "exampleCount" INTEGER NOT NULL DEFAULT 0,
    "acceptedCount" INTEGER NOT NULL DEFAULT 0,
    "rejectedCount" INTEGER NOT NULL DEFAULT 0,
    "metadata" JSONB NOT NULL DEFAULT '{}',

    CONSTRAINT "AgentTrainingUpload_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "GitHubResearchJob" (
    "id" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    "userId" TEXT NOT NULL,
    "repoOwner" TEXT NOT NULL,
    "repoName" TEXT NOT NULL,
    "repoUrl" TEXT NOT NULL,
    "infrastructureGoals" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "minTrustScore" DOUBLE PRECISION NOT NULL DEFAULT 0.5,
    "minCompatibilityScore" DOUBLE PRECISION NOT NULL DEFAULT 0.5,
    "minValueScore" DOUBLE PRECISION NOT NULL DEFAULT 0.5,
    "status" "GitHubResearchJobStatus" NOT NULL DEFAULT 'QUEUED',
    "entriesIngested" INTEGER NOT NULL DEFAULT 0,
    "entriesRejected" INTEGER NOT NULL DEFAULT 0,
    "summary" TEXT,
    "findings" JSONB NOT NULL DEFAULT '{}',
    "lastError" TEXT,

    CONSTRAINT "GitHubResearchJob_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "TaskBoardTask" (
    "id" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    "userId" TEXT NOT NULL,
    "type" "TaskBoardTaskType" NOT NULL,
    "status" "TaskBoardTaskStatus" NOT NULL DEFAULT 'QUEUED',
    "priority" INTEGER NOT NULL DEFAULT 0,
    "title" TEXT NOT NULL,
    "description" TEXT,
    "payload" JSONB NOT NULL DEFAULT '{}',
    "result" JSONB,
    "startedAt" TIMESTAMP(3),
    "completedAt" TIMESTAMP(3),
    "attempts" INTEGER NOT NULL DEFAULT 0,
    "lastError" TEXT,
    "agentTrainingUploadId" TEXT,
    "gitHubResearchJobId" TEXT,

    CONSTRAINT "TaskBoardTask_pkey" PRIMARY KEY ("id")
);

-- CreateTable
CREATE TABLE "WiliEntry" (
    "id" TEXT NOT NULL,
    "createdAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" TIMESTAMP(3) NOT NULL,
    "userId" TEXT,
    "source" "WiliEntrySource" NOT NULL,
    "sourceUrl" TEXT,
    "sourceRef" TEXT,
    "title" TEXT NOT NULL,
    "summary" TEXT NOT NULL,
    "content" TEXT NOT NULL,
    "trustScore" DOUBLE PRECISION NOT NULL DEFAULT 0,
    "compatibilityScore" DOUBLE PRECISION NOT NULL DEFAULT 0,
    "valueScore" DOUBLE PRECISION NOT NULL DEFAULT 0,
    "reasoningNotes" TEXT,
    "evaluatedGoals" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "tags" TEXT[] DEFAULT ARRAY[]::TEXT[],
    "metadata" JSONB NOT NULL DEFAULT '{}',
    "isRetracted" BOOLEAN NOT NULL DEFAULT false,
    "retractedAt" TIMESTAMP(3),
    "gitHubResearchJobId" TEXT,

    CONSTRAINT "WiliEntry_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE INDEX "AgentTrainingUpload_userId_status_idx" ON "AgentTrainingUpload"("userId", "status");

-- CreateIndex
CREATE INDEX "AgentTrainingUpload_agentGraphId_idx" ON "AgentTrainingUpload"("agentGraphId");

-- CreateIndex
CREATE INDEX "GitHubResearchJob_userId_status_idx" ON "GitHubResearchJob"("userId", "status");

-- CreateIndex
CREATE INDEX "GitHubResearchJob_repoOwner_repoName_idx" ON "GitHubResearchJob"("repoOwner", "repoName");

-- CreateIndex
CREATE UNIQUE INDEX "TaskBoardTask_agentTrainingUploadId_key" ON "TaskBoardTask"("agentTrainingUploadId");

-- CreateIndex
CREATE UNIQUE INDEX "TaskBoardTask_gitHubResearchJobId_key" ON "TaskBoardTask"("gitHubResearchJobId");

-- CreateIndex
CREATE INDEX "TaskBoardTask_userId_status_idx" ON "TaskBoardTask"("userId", "status");

-- CreateIndex
CREATE INDEX "TaskBoardTask_type_status_idx" ON "TaskBoardTask"("type", "status");

-- CreateIndex
CREATE INDEX "TaskBoardTask_status_priority_createdAt_idx" ON "TaskBoardTask"("status", "priority", "createdAt");

-- CreateIndex
CREATE INDEX "WiliEntry_userId_idx" ON "WiliEntry"("userId");

-- CreateIndex
CREATE INDEX "WiliEntry_source_idx" ON "WiliEntry"("source");

-- CreateIndex
CREATE INDEX "WiliEntry_gitHubResearchJobId_idx" ON "WiliEntry"("gitHubResearchJobId");

-- CreateIndex
CREATE INDEX "WiliEntry_trustScore_idx" ON "WiliEntry"("trustScore");

-- CreateIndex
CREATE INDEX "WiliEntry_compatibilityScore_idx" ON "WiliEntry"("compatibilityScore");

-- AddForeignKey
ALTER TABLE "AgentTrainingUpload" ADD CONSTRAINT "AgentTrainingUpload_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "GitHubResearchJob" ADD CONSTRAINT "GitHubResearchJob_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "TaskBoardTask" ADD CONSTRAINT "TaskBoardTask_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE CASCADE ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "TaskBoardTask" ADD CONSTRAINT "TaskBoardTask_agentTrainingUploadId_fkey" FOREIGN KEY ("agentTrainingUploadId") REFERENCES "AgentTrainingUpload"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "TaskBoardTask" ADD CONSTRAINT "TaskBoardTask_gitHubResearchJobId_fkey" FOREIGN KEY ("gitHubResearchJobId") REFERENCES "GitHubResearchJob"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "WiliEntry" ADD CONSTRAINT "WiliEntry_userId_fkey" FOREIGN KEY ("userId") REFERENCES "User"("id") ON DELETE SET NULL ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE "WiliEntry" ADD CONSTRAINT "WiliEntry_gitHubResearchJobId_fkey" FOREIGN KEY ("gitHubResearchJobId") REFERENCES "GitHubResearchJob"("id") ON DELETE SET NULL ON UPDATE CASCADE;
