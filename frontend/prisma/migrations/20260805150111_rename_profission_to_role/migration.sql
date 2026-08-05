/*
  Warnings:

  - You are about to drop the column `profission` on the `User` table. All the data in the column will be lost.

*/
-- AlterTable
ALTER TABLE "User" DROP COLUMN "profission",
ADD COLUMN     "role" TEXT NOT NULL DEFAULT 'consultor';
